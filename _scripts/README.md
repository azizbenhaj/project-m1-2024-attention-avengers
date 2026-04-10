# Scripts

The directory has two main functionalities: 
1. **UI**: used for evaluating responses from ChatGPT;
2. **prompting**: implementation of different prompting strategies.

## Setup

### Virtual Environment

First, create virtual environment from the project root:

```bash
python3.9 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Configuration File

Additionally, create `.env` file to `config/` directory with the following content:

```text
API_BASE=...
API_KEY=...
SCIPER=...
TAVILY_API_KEY=...
```

Notice that Tavily API key you must create yourself [here](https://tavily.com/). 
We are using it for ReAct prompting strategy (searching the web).

### Raw Data

Finally, copy your JSON file (raw questions) under `data/` with name `raw_{sciper}.json`.

## UI

The example of running UI can be found from `notebooks/ui.ipynb`. 
There are few things to keep in mind: 

- it's a result of 1 day work, so there are certainly edge cases that don't work;
- some questions might have Latex, which seems to be faulty and especially web-based UI is incapable of handling that (PyCharm seems to be working better).


## Prompting

One of the underlying functionalities of the UI is prompting (see `prompting.py`). 
We have implemented thus far:

- **[zero-shot chain-of-thought](https://arxiv.org/abs/2205.11916)**: simply prime with "let's think step by step";
- **[impersonation](https://arxiv.org/abs/2305.14930)**: prime the model to be "an expert";
- **[ReAct](https://arxiv.org/abs/2210.03629)**: let the model act on its ideas and use search engine;
- **[meta-prompting](https://arxiv.org/abs/2401.12954)**: using the idea of another LLM giving feedback;
- **[tree-of-thoughts](https://arxiv.org/abs/2305.08291)**: several experts giving inputs;
- **[tipping](https://arxiv.org/abs/2312.16171)**: promise a tip if the model responds well;
- **[penalization](https://arxiv.org/abs/2312.16171)**: threat with penalization if the model doesn't.
