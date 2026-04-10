"""utils.py: helper functions for both UI and prompting."""

import json
import os
import re
import gpt_wrapper

from dotenv import load_dotenv
from pathlib import Path
from typing import List
from typing import Union
from gpt_wrapper.chat import Chat

from langchain_core.agents import AgentAction, AgentFinish
from langchain.agents.agent import AgentOutputParser


def set_api_key() -> None:
    """Set API key for GPT wrapper."""
    load_env()
    gpt_wrapper.api_base = os.getenv("API_BASE")
    gpt_wrapper.api_key = os.getenv("API_KEY")


def get_chat(chat_name: str) -> Chat:
    if not gpt_wrapper.api_key:
        set_api_key()

    chats = Chat.list(name=chat_name)

    if chats:
        return chats[0]
    return Chat.create(chat_name)


def prompt_to_html(prompt: str) -> str:
    """
    Clean prompt so that it would be readable for HTML.

    Args:
        prompt (str): prompt with '\n' and some other pythonic elements

    Returns:
        cleaned_prompt (str): prompt with no new lines as '\n' or '\dots'
    """
    prompt = prompt.replace('\n', '<br>')
    prompt = prompt.replace('\dots', '...')
    return prompt


def load_env() -> None:
    """Load environment variables set in 'config/.env' file."""
    # get root dir and specify file path
    root_dir = Path(__file__).parent.parent
    conf_path = "_config/.env"

    load_dotenv(os.path.join(root_dir, conf_path))


def get_questions() -> dict:
    """Get questions from the input data file provided for us."""
    load_env()
    sciper = os.getenv("SCIPER")
    with open(f'../data/raw_{sciper}.json') as json_file:
        return json.load(json_file)


def get_file_if_exists(filepath: str) -> List[dict]:
    """Get evaluations from file if already there."""
    if Path(filepath).is_file():
        with open(filepath) as json_file:
            return json.load(json_file)

    return []


def save_file(eval: list, filepath: str) -> None:
    """Save evaluations (pairs) to file."""
    with open(filepath, 'w') as convert_file:
        convert_file.write(json.dumps(eval))


def get_react_response(chain: str) -> str:
    """Concatenate together observations and final answer."""
    observ_pattern = r"Observation: (.*?)(?:\b(?:Question|Thought|Action|Action Input)\b|$)"
    observations = re.findall(observ_pattern, chain, re.DOTALL)
    observations = [s.replace('\n', '') for s in observations]

    final_ans_pattern = r"Final Answer: (.*)"
    final_response = re.findall(final_ans_pattern, chain)

    return " ".join(observations + final_response)


class ReActCustomOutputParser(AgentOutputParser):
    """Custom (hack) parser for the ReAct agent. Otherwise, it kept failing."""

    def parse(self, text: str) -> Union[AgentAction, AgentFinish]:
        if "Final Answer" in text:
            return AgentFinish({"output": text}, text)

    @property
    def _type(self) -> str:
        return "react"
