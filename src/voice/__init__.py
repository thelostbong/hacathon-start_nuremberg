"""Voice assistant: the manager asks by voice, the planner's tools answer.

The language model only chooses a tool and copies the manager's words into its arguments.
Dates are resolved in code, every number comes from the forecast or the planner tables, and
the spoken answer is built from templates in src/voice/speech.py.
"""
