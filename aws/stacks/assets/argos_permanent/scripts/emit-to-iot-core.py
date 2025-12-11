import argparse
import dataclasses
import time
import typing

from _load_sys_path import noop
from scripts.utils.args_parsers import (
    IoTCoreMQTTConfigDev,
    IoTCoreMQTTConfigType,
    IoTCoreMQTTConfigTest,
    IoTCoreMQTTConfigBase,
)
from scripts.utils.data_file import get_events
from scripts.utils.mqtt import prepare_mqtt, MqttMessageSender

noop()


@dataclasses.dataclass
class EmitterConfig:
    environment: typing.Literal["dev", "test"]
    device_serial: str
    device_cert_file: str
    device_private_key_file: str
    input_file: str
    delay_interval: int


def emit_to_iot_core(emitter_config: EmitterConfig, mqtt_config: IoTCoreMQTTConfigType):
    mqtt_message_sender = MqttMessageSender(
        client=prepare_mqtt(
            mqtt_config,
            device_cert_file=emitter_config.device_cert_file,
            device_private_key_file=emitter_config.device_private_key_file,
            client_id=emitter_config.device_serial,
        ),
        topic_template=mqtt_config.clean_topic_url,
        qos=mqtt_config.qos,
    )

    counter = 0
    for event_data in get_events(
        input_file=emitter_config.input_file,
        default_device_serial=emitter_config.device_serial,
    ):
        print(f"Sending message for measurement {event_data['measurement_id']}")
        counter += 1
        if counter % 20 == 0:
            print(f"Sending message: {counter}")
        mqtt_message_sender.publish_event_message(**event_data)
        time.sleep(emitter_config.delay_interval)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="""Process a list of RDP messages coming from a json and emulate lambda function or send them to 
IoTCore URL as MQTT messages""",
    )
    parser.add_argument(
        "environment",
        default="dev",
        type=str,
        choices=["dev", "test"],
        help="Environment to send data to. Can be 'dev' or 'test'",
    )
    parser.add_argument(
        "input_file",
        type=str,
        help="Input file path. Can have extension .json, or .bin.",
    )
    parser.add_argument(
        "--device-serial",
        required=False,
        type=str,
        help="Argos device serial, e.g. AG000001. If not provided, the serial in the data will be used but it should "
        "be registered in the MYTD2 instance where this script is going to run.\n"
        "If device serial is defined and the uploaded json contains data from more than one measurements, "
        "the script may cause unexpected errors if the data as same start time.\n"
        "If the device serial is not registered in IoT Core (provisioned in Mytd2 instance), the client will fail to "
        "send messages.",
    )
    parser.add_argument(
        "--device-cert-file",
        required=True,
        type=str,
        help="Path to device certificate. This should match the device serial in the data or the one defined by "
        "--device-serial argument.",
    )
    parser.add_argument(
        "--device-private-key-file",
        required=True,
        type=str,
        help="Path to device private key file. This should match the device serial in the data or the one defined by "
        "--device-serial argument.",
    )
    parser.add_argument(
        "--delay-interval",
        type=int,
        default="1",
        help="Time (in seconds) to wait before sending next payload.",
    )

    IoTCoreMQTTConfigBase.add_config_arguments(
        parser,
        group=True,
        group_title="MQTT Configuration Arguments",
        group_description="These options are only required if the --emit-messages option is set.",
    )
    _emitter_config: EmitterConfig = EmitterConfig(
        **{
            key: value
            for key, value in vars(parser.parse_args()).items()
            if not key.startswith("mqtt_")
        }
    )

    iot_core_config_class: typing.Type[IoTCoreMQTTConfigType] = (
        IoTCoreMQTTConfigDev
        if _emitter_config.environment == "dev"
        else IoTCoreMQTTConfigTest
    )

    _mqtt_config: IoTCoreMQTTConfigType = iot_core_config_class.get_config_from_args(
        parser.parse_args().__dict__
    )
    emit_to_iot_core(emitter_config=_emitter_config, mqtt_config=_mqtt_config)
