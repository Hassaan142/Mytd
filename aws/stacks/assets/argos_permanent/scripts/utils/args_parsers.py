import argparse
import dataclasses
import typing

from scripts.utils.general import get_base_url


@dataclasses.dataclass
class IoTCoreMQTTConfigBase:
    aws_ca_cert_file: str
    device_cert_file: str
    device_private_key_file: str
    host: str
    port: str = 8883
    username: str = None
    password: str = None
    keep_alive: bool = False
    topic_url: str = "argos/devices/+/up/+/"
    qos: int = 1
    iot_core_enabled: bool = True

    @classmethod
    def _get_description(cls, field_name: str) -> str:
        return {
            "host": "MQTT Host",
            "port": "MQTT Port",
            "username": "MQTT Username",
            "password": "MQTT Password",
            "topic_url": "Topic url template with two positional placeholders. Default: argos/devices/{}/up/{}/",
            "keep_alive": "Keep connection alive",
            "qos": "MQTT quality of service value",
            "iot_core_enabled": "Messages are being sent to IoTCore",
            "aws_ca_cert_file": "AWS CA Cert",
            "device_cert_file": "Device Cert",
            "device_private_key_file": "Device Private Key file",
        }[field_name]

    @property
    def clean_topic_url(self):
        # This is a little jank but should work as long as input is in either one or the other way
        # Supported types:
        #   - topic/rule/{}/supported/{}/
        #   - topic/rule/+/supported/+/
        return self.topic_url.replace("+", "{}")

    @classmethod
    def add_config_arguments(
        cls,
        parser: argparse.ArgumentParser,
        group: bool,
        group_title: str = "MQTT Configuration Arguments",
        group_description: str = None,
        exclude: list = None,
    ):
        exclude = exclude or []
        argument_prefix = "--mqtt"
        arguments_container = (
            parser
            if not group
            else parser.add_argument_group(
                title=group_title,
                description=group_description,
            )
        )
        for field in dataclasses.fields(cls):
            if (
                field.default != dataclasses.MISSING
                or field.default_factory != dataclasses.MISSING
                or field.name in exclude + ["host"]
            ):
                continue
            arguments_container.add_argument(
                f"{argument_prefix}-{field.name.replace('_', '-')}",
                required=False,
                help=cls._get_description(field.name),
            )

    @classmethod
    def get_config_from_args(
        cls, args_dict: typing.Dict[str, str]
    ) -> "IoTCoreMQTTConfigType":
        kwargs = {
            key[5:]: value
            for key, value in args_dict.items()
            if key.startswith("mqtt_")
        }
        return cls(**kwargs)


@dataclasses.dataclass
class IoTCoreMQTTConfigTest(IoTCoreMQTTConfigBase):
    host: str = f"iot.{get_base_url('test')}"


@dataclasses.dataclass
class IoTCoreMQTTConfigDev(IoTCoreMQTTConfigBase):
    host: str = f"iot.{get_base_url('dev')}"
    # host: str = "ajxqxjlu4c7i4-ats.iot.eu-central-1.amazonaws.com"


IoTCoreMQTTConfigType = typing.Union[
    IoTCoreMQTTConfigBase, IoTCoreMQTTConfigTest, IoTCoreMQTTConfigDev
]
