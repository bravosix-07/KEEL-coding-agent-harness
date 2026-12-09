from importlib import import_module

STAGES = [import_module(f'plugins.plugin_{k:02d}') for k in range(1, 24 + 1)]


def run_pipeline(x):
    for stage in STAGES:
        x = stage.transform(x)
    return x
