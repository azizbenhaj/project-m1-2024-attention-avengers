import os
from argparse import Namespace
from datetime import datetime
from typing import Dict, Optional

import ipywidgets as widgets
from ipywidgets import HBox, Label, Layout

from _scripts.prompting import get_prompt, CustomLLM
from _scripts.utils import get_questions, prompt_to_html, get_file_if_exists, save_file, load_env


class WidgetManager:
    """
    UI class for prompting and evaluating prompt candidates.
        To analyse the full preference data use method 'display()'.

    Args:
        strategies (Dict[str, callable]): prompting strategies with names and callables.
    """

    CRITERIA = [
        'overall', 'correctness', 'relevance', 'clarity',
        'completeness', 'conciseness', 'engagement'
    ]

    def __init__(self, strategies: Dict[str, callable]):

        self.i = 0  # to keep track of questions answered

        load_env()
        self.sciper = os.getenv("SCIPER")

        self.questions = get_questions()  # raw questions
        self.evaluations = get_file_if_exists(f'../data/{self.sciper}.json')  # if some q-s have already been evaluated
        self.stats = get_file_if_exists(f'../data/stats_{self.sciper}.json')

        self.i += len(self.evaluations)

        self.strategies = strategies
        self.responses = {}

        self._initiate_ui(list(strategies.keys()))  # generate widgets

    ######################################
    #            Main Function           #
    ######################################

    def display(self):
        """
        Format the widgets and return UI.

        Returns:
            ui (widgets.VBox): template of UI with all the components
        """
        # generate section titles
        template = "<h2 style='font-size:24px'>{}</h2>"
        title_question = widgets.HTML(value=template.format('Question'))
        title_candidates = widgets.HTML(value=template.format('Candidates'))
        title_criteria = widgets.HTML(value=template.format('Criteria'))
        title_progress = widgets.HTML(value=template.format('Progress'))

        # set up sections
        section_progress = [title_progress, self.progress, self.progress_budget]
        section_question = [title_question, self.question_row, self.button_q_row, self.question]
        section_candidates = [self.tab, self.button_gpt_row, title_candidates, self.candidate_row]
        section_criteria = [title_criteria] + self.criteria_rows + [self.button_row]

        # put it all together
        ui = section_progress + section_question + section_candidates + section_criteria + [self.output]

        return widgets.VBox(ui)

    ######################################
    #              Callbacks             #
    ######################################

    def pick_question(self, button):
        """Callback for picking a certain question."""
        # Use filter function with a lambda function to filter the list
        # find the dictionary
        found_dict = self._find_question_from_dict(self.course_id.value, self.question_id.value)

        if found_dict is not None:
            self.question.value = self._get_question(found_dict)
            self._reset_widgets()

    def update_responses(self, button):
        """Callback for prompting GPT for answers."""
        question_dict = self._find_question_from_dict(self.course_id.value, self.question_id.value)
        date = datetime.today().strftime('%Y_%m_%d')
        llm = None  # creat just in case

        for strategy, strategy_func in self.strategies.items():
            strategy_snake = strategy.lower().replace(" ", "_")
            chat_name = f"{strategy_snake}_{date}_{question_dict['question_id']}"
            llm = CustomLLM(chat_name)
            id, response = strategy_func(question_dict, llm)
            self.responses[strategy] = {'chat_id': id, 'response': response}

        # update budget widget based on the queries
        current_situation = llm.chat.budget()
        self.progress_budget.value = current_situation['usage']
        self.progress_budget.description = f"Budget... ({current_situation['usage']}/{current_situation['limit']}):"

        self.tab.children = [
            widgets.HTMLMath(
                response['response']
            ) for response in self.responses.values()]

    def save_evaluation(self, button):
        """Callback for saving the evaluation and cleaning the UI."""

        question = self._find_question_from_dict(self.course_id.value, self.question_id.value)

        response = {
            "course_id": question['course_id'],
            "question_id": question['question_id'],
            "question": question['question_body'],
            "A_chat_id": self.responses[self.better.value]['chat_id'],
            "B_chat_id": self.responses[self.worse.value]['chat_id'],
            "A": self.responses[self.better.value]['response'],
            "B": self.responses[self.worse.value]['response'],
            "ranking_criteria": {
                "overall": self.criteria[0].value,
                "correctness": self.criteria[1].value,
                "relevance": self.criteria[2].value,
                "clarity": self.criteria[3].value,
                "completeness": self.criteria[4].value,
                "other": f"Conciseness: {self.criteria[5].value}; Engagement: {self.criteria[0].value}"
            }
        }

        # add notice to the result file that response has been modified compared to original
        response_edited = ['ReAct', 'Three-of-Thoughts']

        if self.better.value in response_edited:
            response['modified_A'] = True

        if self.worse.value in response_edited:
            response['modified_B'] = True

        # create statistics dict
        q_stats = {
            "course_id": question['course_id'],
            "question_id": question['question_id'],
            "A": self.better.value,
            "B": self.worse.value
        }

        # overwrite if exists or append if not to evaluations
        idx = self._find_index_from_dict(question['course_id'], question['question_id'])

        if idx is not None:
            self.evaluations[idx] = response
            self.stats[idx] = q_stats
        else:
            self.evaluations.append(response)
            self.stats.append(q_stats)

        save_file(self.evaluations, f'../data/{self.sciper}.json')
        save_file(self.stats, f'../data/stats_{self.sciper}.json')

        # increment counter and update UI (new q + reset evaluation)
        self.i += 1 if idx is None else 0

        if len(self.questions) == self.i:
            self.question.value = "All questions have been answered. Feel free to manually pick any."
        else:
            self.question.value = self._get_question()

        self.progress.value = self.i
        self.progress.description = f'Questions... ({len(self.evaluations)}/{len(self.questions)}):'

        self.course_id.value = self.questions[self.i]['course_id']
        self.question_id.value = self.questions[self.i]['question_id']

        self._reset_widgets()

    ######################################
    #           Helper Functions         #
    ######################################

    def _find_index_from_dict(self, course_id: int, question_id: int):
        """
        Find the index of a dictionary with specified course_id and question_id.

        Parameters:
            course_id (int): The value of course_id to search for.
            question_id (int): The value of question_id to search for.

        Returns:
            int or None: The index of the matching dictionary if found, otherwise None.
        """
        for index, item in enumerate(self.evaluations):
            if item.get("course_id") == course_id and item.get("question_id") == question_id:
                return index
        return None

    def _find_question_from_dict(self, course_id: int, question_id: int) -> Optional[dict]:
        """
        Find question from the dictionary.

        Args:
            course_id (int): self-explanatory
            question_id (int): self-explanatory

        Returns:
            question_dict (dict): if there exists one like it
        """
        lambda_func = lambda x: x["course_id"] == course_id and x["question_id"] == question_id
        filtered_dicts = filter(lambda_func, self.questions)
        return next(filtered_dicts, None)

    def _initiate_ui(self, strategies: list):
        """
        Initiate widgets for the UI

        Args:
            strategies (List[str]): names of the prompting strategies
        """

        # set up questions progress bar for UI
        self.progress = widgets.IntProgress(
            value=self.i, min=0, max=len(self.questions),
            description=f'Questions... ({len(self.evaluations)}/{len(self.questions)}):',
            style={'bar_color': 'maroon', 'description_width': 'initial'},
            orientation='horizontal'
        )

        # set up budget progress bar for UI
        current_situation = CustomLLM("budget_checker").chat.budget()
        self.progress_budget = widgets.IntProgress(
            min=0,
            value=current_situation['usage'],
            max=current_situation['limit'],
            description=f"Budget... ({current_situation['usage']}/{current_situation['limit']}):",
            style={'bar_color': 'maroon', 'description_width': 'initial'},
            orientation='horizontal'
        )

        is_done = len(self.questions) == self.i
        question = self.questions[self.i] if not is_done else None

        # set up inputs for hand-picking question
        self.course_id = widgets.IntText(
            value=question['course_id'] if question else None,
            description='Course ID:'
        )
        self.question_id = widgets.IntText(
            value=question['question_id'] if question else None,
            description='Question ID:'
        )

        self.question_row = widgets.HBox([self.course_id, self.question_id])

        # create button for picking the question and assign callback
        self.button_q = widgets.Button(description='Pick Question')
        box_layout = widgets.Layout(display='flex', flex_flow='column', align_items='flex-end')
        self.button_q_row = widgets.HBox(children=[self.button_q], layout=box_layout)
        self.button_q.on_click(self.pick_question)

        # set up tabs for UI
        children = [widgets.HTMLMath(value='') for _ in strategies]
        self.tab = widgets.Tab()
        self.tab.children = children
        self.tab.titles = strategies

        # set up question for UI
        if is_done:
            question = "All questions have been answered. Feel free to manually pick any."
        else:
            question = self._get_question()

        self.question = widgets.HTMLMath(
            value=question,
            layout=widgets.Layout(height='250px', align_items='center', justify_content='center', overflow='hidden')
        )

        # create button for querying data and assign callback
        self.button_gpt = widgets.Button(description='Ask GPT')
        box_layout = widgets.Layout(display='flex', flex_flow='column', align_items='flex-end')
        self.button_gpt_row = widgets.HBox(children=[self.button_gpt], layout=box_layout)
        self.button_gpt.on_click(self.update_responses)

        # set up candidate bit of UI
        self.better = widgets.Dropdown(options=strategies, description='A:', index=None)
        self.worse = widgets.Dropdown(options=strategies, description='B:', index=None)
        self.candidate_row = HBox([self.better, self.worse])

        # set up criterion bit of UI
        self.criteria = []
        self.criteria_rows = []

        for criterion in self.CRITERIA:
            toggle = widgets.ToggleButtons(
                options=['A', 'B', 'AB'],
                style={'description_width': 'initial'},
                value=None
            )
            label_layout = Layout(width='100px', height='30px')
            row = HBox([Label(f'{criterion.capitalize()}:', layout=label_layout), toggle])

            self.criteria.append(toggle)
            self.criteria_rows.append(row)

        # create button and assign callback function to button
        self.button = widgets.Button(description='Submit')
        box_layout = widgets.Layout(display='flex', flex_flow='column', align_items='flex-end')
        self.button_row = widgets.HBox(children=[self.button], layout=box_layout)
        self.button.on_click(self.save_evaluation)

        self.output = widgets.Output()

    def _get_question(self, question_dict: dict = None):
        """
        Return correct question based on counter and format the prompt
            to make it compatible with HTML / markdown.

        Returns:
            html_prompt (str): HTML compatible prompt
        """
        if not question_dict:
            question_dict = self.questions[self.i]
        n = Namespace(**question_dict)
        prompt = get_prompt(n.question_body, n.question_options)
        return prompt_to_html(prompt)

    def _reset_widgets(self):
        """Reset selected widgets to their initial state."""
        self.better.index = None
        self.worse.index = None

        for criterion in self.criteria:
            criterion.value = None

        self.tab.children = [widgets.HTMLMath('') for _ in range(len(self.strategies))]
