"""Plugin 21: one stage of the processing pipeline.

Stages are applied in numeric order by registry.run_pipeline. Each stage
adds its own number to the running value; stages must not mutate state.
"""

STAGE = 21
NAME = "stage_21"


def describe():
    return f"{NAME} adds {STAGE} to the value"


def transform(x):
    return x + 21
