# Order Status Tool-Calling Demo

## What is a tool call?
A tool call is the model asking your program to run a function. The model does not
run anything itself. It returns the function name and JSON arguments, your code
runs the function, and you send the result back so the model can answer.

Flow: question -> model requests tool -> code runs it -> result sent back -> final answer

## Run
1. Create a free key at https://console.groq.com/keys
2. Set up (Python 3.10+):

       python -m venv .venv
       source .venv/bin/activate        # Windows: .venv\Scripts\activate
       pip install -r requirements.txt
       cp .env.example .env             # Windows: copy .env.example .env

3. Put your key in `.env`, then:

       python main.py
       python main.py "Where is order A127?"
       python main.py "Status of order Z999?"
