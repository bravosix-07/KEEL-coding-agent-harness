"""Plugin 20: one stage of the processing pipeline.

Stages are applied in numeric order by registry.run_pipeline. Each stage
adds its own number to the running value; stages must not mutate state.
"""

STAGE = 20
NAME = "stage_20"


def describe():
    return f"{NAME} adds {STAGE} to the value"


def transform(x):
    return x + 20
