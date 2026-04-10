"""prompt_templates.py: used for overriding default templates."""


react_template = """
Answer the following questions as best you can. Be detailed and include all the necessary reasoning. You have access to the following tools:

{tools}

Use the following format:

Question: the input question you must answer
Thought: you should always think about what to do
Action: the action to take, should be one of [{tool_names}]
Action Input: the input to the action
Observation: the result of the action
... (this Thought/Action/Action Input/Observation can repeat N times)
Thought: I now know the final answer
Final Answer: the final answer to the original input question

Begin!

Question: {input}
Thought:{agent_scratchpad}
"""

meta_template = """
Assistant has just had the below interaction with a User. Assistant followed their "Instructions" closely. Your job is to critique the Assistant's performance and then revise the Instructions so that Assistant would thoroughly and correctly respond in the future.

####

{chat_history}

####

Please reflect on these interactions.

You should first critique Assistant's performance. What could Assistant have done better? What is missing from the reasoning? Indicate this with "Critique: ...".

You should next revise the Instructions so that Assistant would thoroughly and correctly respond in the future. Don't forget any important details in the Instructions! Indicate the new Instructions by "Instructions: ...".
"""

tot_prefix = """
Imagine three different experts are answering this question thoroughly.
All experts will write down 1 step of their thinking,
then share it with the group.
Then all experts will go on to the next step, etc.
If any expert realises they're wrong at any point then they leave.

Conclude by using the input of experts and give the best response. Do not mention Experts in the best response.
Indicate the best response by "Best Response: ..." 

The question is ...
"""
