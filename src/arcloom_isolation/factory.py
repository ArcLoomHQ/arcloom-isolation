from arcloom_config import Factory
from . import ProcessExecutor
from .container import ContainerExecutor

process = Factory("executor", "1", ProcessExecutor)

container = Factory("executor", "1", ContainerExecutor)
