from __future__ import annotations
import typing

if typing.TYPE_CHECKING:
    from system.models import Patch, Update, BaseUpdate


class SystemException(Exception):
    """General exception for system package"""


class PatchException(SystemException):
    """General Exception for patch model"""


class UpdateException(SystemException):
    """General Exception for patch model"""


class SystemUpdateAllocateException(PatchException):
    """
    General Exception for issues that arise with allocating a system update to a measuring instrument.
    System updates can either be Patch objects or Update objects
    """

    def __init__(
        self,
        measuring_instrument,
        *,
        system_update: typing.Union[BaseUpdate, Patch, Update] = None,
        default_message: str = None,
    ):
        self.system_update: typing.Union[BaseUpdate, Patch, Update] = system_update
        self.measuring_instrument = measuring_instrument
        self.default_message = default_message
        super().__init__()

    def __str__(self) -> str:
        return self.default_message


class SystemUpdateAllocateInstrumentVersionDoesNotMatch(SystemUpdateAllocateException):
    """
    Raised when allocating a system update to a measuring instrument and the version of the measuring instrument does
    not match the system update version expression
    """

    def __str__(self):
        return (
            f"{self.system_update} can not be allocated for {self.measuring_instrument}. "
            f"Instrument version '{self.measuring_instrument.version}' does not match version "
            f"expression {self.system_update.version_expr}."
        )


class SystemUpdateAllocateInstrumentTypeDoesNotMatch(SystemUpdateAllocateException):
    """
    Raised when allocating a system update to a measuring instrument and the instrument type of the measuring instrument
    does not match the instrument type of the system update
    """

    def __str__(self):
        return (
            f"{self.system_update} can not be allocated for measuring instrument `{self.measuring_instrument}`. "
            f"Instrument type `{self.measuring_instrument.instrument_type}` does not match instrument "
            f"type `{self.system_update.instrument_type}`."
        )


class SystemUpdateAllocateInstrumentNotProvisionedYet(SystemUpdateAllocateException):
    """
    Raised when allocating a system update to a measuring instrument and the instrument has not been provisioned yet
    """

    def __str__(self):
        return (
            f"{self.system_update} can not be allocated for measuring instrument `{self.measuring_instrument}`. "
            f"Instrument `{self.measuring_instrument}` has not been provisioned yet."
        )


class PatchConfirmException(PatchException):
    """General Exception for patch confirm method"""

    def __init__(self, patch, measuring_instrument):
        self.patch = patch
        self.measuring_instrument = measuring_instrument
        super().__init__()


class PatchConfirmInstrumentNotProvisionedYet(PatchConfirmException):
    """Raised when confirming a patch has been applied and the instrument has not been provisioned yet"""

    def __str__(self):
        return (
            f"Patch `{self.patch.level}` can not be confirmed for `{self.measuring_instrument}`. "
            f"Instrument `{self.measuring_instrument}` has not been provisioned yet."
        )


class PatchConfirmInstrumentAlreadyConfirmed(PatchConfirmException):
    """Raised when confirming a patch that has already been confirmed"""

    def __str__(self):
        return (
            f"Patch `{self.patch.level}` can not be confirmed for `{self.measuring_instrument}`. "
            f"Patch `{self.measuring_instrument}` is already confirmed."
        )
