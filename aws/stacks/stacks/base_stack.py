import abc
import jsii
from aws_cdk import Stack
from constructs import Construct

from stacks.utils.ssm import write_ssm_param
from stacks.utils.ssm_parameters import (
    SsmParameters,
    BaseStackParams,
)


class StackBaseMeta(abc.ABC, jsii.JSIIMeta):
    pass


class StackBase(Stack, metaclass=StackBaseMeta):
    ssm_params: SsmParameters = None
    stack_ssm_params: BaseStackParams = None

    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        self.ssm_params = kwargs.pop("ssm_params")
        self.stack_ssm_params = kwargs.pop("stack_ssm_params")

        super().__init__(scope, construct_id, **kwargs)

    def _final_steps(self):
        write_ssm_param(self, self.stack_ssm_params.stack_ready, "1")


class BaseStack(StackBase):
    stack_ssm_params: BaseStackParams = None

    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)
        self._final_steps()
