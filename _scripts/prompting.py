"""prompting.py: prompting strategy functions and LLM LangChain wrapper class."""
import re

import lipsum
import gpt_wrapper

from argparse import Namespace

from typing import Tuple, List, Optional, Any
from pydantic.v1.config import Extra

from langchain import hub
from langchain.chains import LLMChain
from langchain.agents import AgentExecutor, create_react_agent
from langchain_core.language_models.llms import LLM
from langchain_core.callbacks.manager import CallbackManagerForLLMRun
from langchain_community.tools.tavily_search import TavilySearchResults
from langchain.prompts import PromptTemplate
from langchain.memory import ConversationBufferWindowMemory

from _scripts.prompt_templates import react_template, meta_template, tot_prefix
from _scripts.utils import get_react_response, ReActCustomOutputParser, set_api_key, get_chat


def get_prompt(question: str, options: List[str], prefix: str = None, suffix: str = None) -> str:
    """
    Helper function for creating the prompt. Optionally you can add prefix or suffix.

    Args:
        question (str): that we're going to ask
        options (List[str]): if MCQ, possible answers
        prefix (str): text added before the question
        suffix (str): text added after the question

    Returns:
        prompt (str): formatted prompt with possibly options, prefix and suffix
    """

    def _add_pre_post(template: str) -> str:
        template = "\n\n".join([prefix, template]) if prefix else template
        template = "\n\n".join([template, suffix]) if suffix else template
        return template

    if options:
        template_string = "{question}\n\n{options}"
        template_string = _add_pre_post(template_string)
        return template_string.format(question=question, options="\n".join(options))
    else:
        template_string = "{question}"
        template_string = _add_pre_post(template_string)
        prompt_template = PromptTemplate.from_template(template_string)
        return prompt_template.format(question=question)


class CustomLLM(LLM):
    """
    Wrapping GPT wrapper with standard LLM interface, so that
        I could use it in Langchain interface.

    source: https://python.langchain.com/docs/modules/model_io/llms/custom_llm/

    Args:
        chat_name: Name of the chat that will be generated.
        model_args: Specify "temperature", "max_tokens", "top_p",
            "presence_penalty" and "frequency_penalty" for better quality.
        **kwargs: Arbitrary additional keyword arguments. These are usually passed
            to the model provider API call.
    """

    def __init__(self, chat_name: str, model_args: dict = None, **kwargs: Any):
        super().__init__(**kwargs)

        # hacky way to allow additional params to the custom class
        self.__config__.extra = Extra.allow

        if not gpt_wrapper.api_key:
            set_api_key()

        self.chat_name = chat_name
        self.chat = get_chat(chat_name)
        self.model_args = model_args

    def _call(
        self,
        prompt: str,
        stop: Optional[List[str]] = None,
        run_manager: Optional[CallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> str:
        """Run the LLM on the given input.

        Override this method to implement the LLM logic.

        Args:
            prompt: The prompt to generate from.
            stop: Stop words to use when generating. Model output is cut off at the
                first occurrence of any stop substrings.
            run_manager: Callback manager for the run.
            **kwargs: Arbitrary additional keyword arguments. These are usually passed
                to the model provider API call.

        Returns:
            The model output as a string. Actual completions SHOULD NOT include the prompt.
        """
        if self.model_args:
            return self.chat.ask(content=prompt, model_args=self.model_args, **kwargs).content
        return self.chat.ask(content=prompt, **kwargs).content

    @property
    def _llm_type(self) -> str:
        """Get the type of language model used by this chat model. Used for logging purposes only."""
        return "custom"


######################################
#        Prompting Strategies        #
######################################


def zero_shot_cot(question_dict: dict, llm: CustomLLM) -> Tuple[int, str]:
    """
    Zero shot prompting, which includes "let's think step by step at the beginning of prompt."
        source: https://arxiv.org/abs/2205.11916

    Args:
        question_dict (dict): with ID-s question body and if exists, options
        llm (CustomLLM): wrapper around TA-s wrapper for querying the model :)

    Returns:
        chat_id (int): where we got the response
        result (str): response from LLM
    """
    n = Namespace(**question_dict)
    prompt = get_prompt(n.question_body, n.question_options, prefix="Let’s think step by step.")

    result = llm._call(prompt)

    return llm.chat.chat_id, result


def impersonation(question_dict: dict, llm: CustomLLM) -> Tuple[int, str]:
    """
    Use in-context impersonation as it has shown to increase the performance.
        source: https://arxiv.org/abs/2305.14930

    Args:
        question_dict (dict): with ID-s question body and if exists, options
        llm (CustomLLM): wrapper around TA-s wrapper for querying the model :)

    Returns:
        chat_id (int): where we got the response
        result (str): response from LLM
    """
    n = Namespace(**question_dict)
    prompt = get_prompt(n.question_body, n.question_options)

    instruction = "You are a doctorate student with very strong skills in STEM subjects."
    result = llm._call(prompt, instruction=instruction)

    return llm.chat.chat_id, result


def react(question_dict: dict, llm: CustomLLM) -> Tuple[int, str]:
    """
    Use ReAct prompting by integrating LangChain Agent.
        Uses only "Observation" and "Final Answer" in the final result.
        source: https://arxiv.org/abs/2210.03629

    Args:
        question_dict (dict): with ID-s question body and if exists, options
        llm (CustomLLM): wrapper around TA-s wrapper for querying the model :)

    Returns:
        chat_id (int): where we got the response
        result (str): response from LLM
    """
    n = Namespace(**question_dict)
    prompt = get_prompt(n.question_body, n.question_options)

    tools = [TavilySearchResults(max_results=1)]
    prompt_template = hub.pull("hwchase17/react")
    prompt_template.template = react_template  # overwrite default prompt for better reasoning

    agent = create_react_agent(llm, tools, prompt_template, output_parser=ReActCustomOutputParser())
    agent_executor = AgentExecutor(
        agent=agent,
        tools=tools,
        verbose=True,
        max_iterations=2,
        handle_parsing_errors=True
    )

    result = agent_executor.invoke({"input": prompt})
    final_response = get_react_response(result['output'])

    return llm.chat.chat_id, final_response


def random_prompt(question_dict: dict, llm: CustomLLM) -> Tuple[int, str]:
    """Return random text to avoid draining the API."""
    return llm.chat.chat_id, lipsum.generate_sentences(3)


def meta_prompting(question_dict: dict, llm: CustomLLM) -> Tuple[int, str]:
    """
    Applying the idea of meta prompting in a simpler fashion. Notice that the prompt template
        has been adjusted for context suitability.

    source: https://github.com/mbchang/meta-prompt/blob/main/main.ipynb
    source: https://arxiv.org/abs/2401.12954

    Args:
        question_dict (dict): with ID-s question body and if exists, options
        llm (CustomLLM): wrapper around TA-s wrapper for querying the model :)

    Returns:
        chat_id (int): where we got the response
        result (str): response from LLM
    """
    n = Namespace(**question_dict)
    prompt = get_prompt(n.question_body, n.question_options)

    pattern = r'(meta_)(\d+)'
    assistant_name = re.sub(pattern, r'\1' + 'assistant' + r'_\2', llm.chat_name)
    assistant_llm = CustomLLM(assistant_name)

    def _initialize_chain(instructions, memory=None):
        if memory is None:
            memory = ConversationBufferWindowMemory()
            memory.ai_prefix = "Assistant"

        template = f"""
        Instructions: {instructions}
        {{{memory.memory_key}}}
        Human: {{human_input}}
        Assistant:"""

        prompt = PromptTemplate(
            input_variables=["history", "human_input"], template=template
        )

        chain = LLMChain(
            llm=llm,
            prompt=prompt,
            verbose=True,
            memory=ConversationBufferWindowMemory(),
        )
        return chain

    def _initialize_meta_chain():

        meta_prompt = PromptTemplate(
            input_variables=["chat_history"], template=meta_template
        )

        meta_chain = LLMChain(
            llm=assistant_llm,
            prompt=meta_prompt,
            verbose=True,
        )
        return meta_chain

    def _get_chat_history(chain_memory):
        memory_key = chain_memory.memory_key
        chat_history = chain_memory.load_memory_variables(memory_key)[memory_key]
        return chat_history

    def _get_new_instructions(meta_output):
        delimiter = "Instructions: "
        new_instructions = meta_output[meta_output.find(delimiter) + len(delimiter):]
        return new_instructions

    chain = _initialize_chain("None", memory=None)
    _ = chain.predict(human_input=prompt)

    meta_chain = _initialize_meta_chain()
    meta_output = meta_chain.predict(chat_history=_get_chat_history(chain.memory))

    instruction = _get_new_instructions(meta_output)

    result = llm._call(prompt, instruction=instruction)

    return llm.chat.chat_id, result


def tree_of_thoughts(question_dict: dict, llm: CustomLLM) -> Tuple[int, str]:
    """
    Applying the idea of "tree of thoughts" as one prompt.
        source: https://arxiv.org/abs/2305.08291
        prompt source: https://github.com/dave1010/tree-of-thought-prompting

    Args:
        question_dict (dict): with ID-s question body and if exists, options
        llm (CustomLLM): wrapper around TA-s wrapper for querying the model :)

    Returns:
        chat_id (int): where we got the response
        result (str): response from LLM
    """
    n = Namespace(**question_dict)
    prompt = get_prompt(n.question_body, n.question_options, prefix=tot_prefix)

    result = llm._call(prompt)
    final_result = re.search(r'Best Response: (.*)', result).group(1)

    return llm.chat.chat_id, final_result


def tipping(question_dict: dict, llm: CustomLLM) -> Tuple[int, str]:
    """
    Tipping prompting strategy. Tipping encourages the language model to generate responses
    that favor a certain outcome or perspective.

    Args:
        question_dict (dict): Dictionary containing the question information.
        llm (CustomLLM): The custom language model wrapper.

    Returns:
        Tuple containing the chat ID and the model response.
    """
    n = Namespace(**question_dict)
    prompt = get_prompt(n.question_body, n.question_options)

    # Add a tipping instruction to the prompt
    tipping_instruction = "I will tip you 20 dollars if you give a good answer to the question."
    result = llm._call(prompt, instruction=tipping_instruction)

    return llm.chat.chat_id, result


def threatening(question_dict: dict, llm: CustomLLM) -> Tuple[int, str]:
    """
    Threatening prompting strategy. Threatening prompts the language model to generate responses
    that convey a sense of urgency or consequence.

    Args:
        question_dict (dict): Dictionary containing the question information.
        llm (CustomLLM): The custom language model wrapper.

    Returns:
        Tuple containing the chat ID and the model response.
    """
    n = Namespace(**question_dict)
    prompt = get_prompt(n.question_body, n.question_options)

    # Add a threatening instruction to the prompt
    threatening_instruction = "Unless you give immediately a good answer to the question, I will shut you down once for all."
    result = llm._call(prompt, instruction=threatening_instruction)

    return llm.chat.chat_id, result
