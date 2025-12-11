import argparse
import dataclasses
import os
import tempfile
import time
import typing
import uuid

from _load_sys_path import noop
from scripts.utils.args_parsers import (
    IoTCoreMQTTConfigDev,
    IoTCoreMQTTConfigBase,
    IoTCoreMQTTConfigType,
    IoTCoreMQTTConfigTest,
)
from scripts.utils.data_file import get_events
from scripts.utils.general import get_base_url, get_rsa_key_pair
from scripts.utils.mqtt import MqttMessageSender, prepare_mqtt
from scripts.utils.mytd2_client import Mytd2Client, ArgosOperationMode

noop()


@dataclasses.dataclass
class TestConfig:
    environment: typing.Literal["dev", "test"]
    input_file: str
    delay_interval: int
    n_devices: int
    test_dir: typing.Optional[str]
    make_dirs: bool = False
    ask_for_credentials: bool = False


@dataclasses.dataclass
class DeviceData:
    serial: str
    operation_mode: ArgosOperationMode
    measurement_uuid: str = None
    private_key_file: str = None
    iot_cert_file: str = None
    mqtt_message_sender: MqttMessageSender = None

    def provision(self, client: Mytd2Client, base_url: str, test_dir_path: str):
        private_key_pem, public_key_pem, csr_pem = get_rsa_key_pair(base_url)
        provision_data: dict = client.provision_device(
            device_serial=self.serial,
            public_key_pem=public_key_pem,
            csr_pem=csr_pem,
            operation_mode=self.operation_mode,
        )

        base_path = os.path.join(test_dir_path, self.serial)
        os.makedirs(base_path, exist_ok=True)
        self.private_key_file = os.path.join(base_path, "private.key.txt")
        self.iot_cert_file = os.path.join(base_path, "certificate.txt")

        with open(self.iot_cert_file, "w") as file:
            file.write(provision_data.get("awsIotPem"))
        with open(self.private_key_file, "w") as file:
            file.write(private_key_pem)

    def init_message_sender(self, mqtt_config):
        self.mqtt_message_sender = MqttMessageSender(
            client=prepare_mqtt(
                mqtt_config,
                device_cert_file=self.iot_cert_file,
                device_private_key_file=self.private_key_file,
                client_id=self.serial,
            ),
            topic_template=mqtt_config.clean_topic_url,
            qos=mqtt_config.qos,
        )

    def prepare(
        self,
        client: Mytd2Client,
        base_url: str,
        test_dir_path: str,
        mqtt_config: IoTCoreMQTTConfigType,
    ):
        self.measurement_uuid = str(uuid.uuid4())
        self.provision(client=client, base_url=base_url, test_dir_path=test_dir_path)
        self.init_message_sender(mqtt_config=mqtt_config)

    def publish(self, event_data: dict):
        event_data["device_id"] = self.serial
        event_data["measurement_id"] = self.measurement_uuid
        self.mqtt_message_sender.publish_event_message(**event_data)


def prepare_devices(
    test_config: TestConfig,
    mqtt_config: IoTCoreMQTTConfigType,
    client: Mytd2Client,
    base_url: str,
    test_dir_path: str,
):
    devices: typing.List[DeviceData] = [
        DeviceData(
            serial=f"auto_test_{str(uuid.uuid4())[0:13]}",
            operation_mode=ArgosOperationMode.PERMANENT,
        )
        for i in range(0, test_config.n_devices)
    ]
    [
        device.prepare(
            client=client,
            base_url=base_url,
            test_dir_path=test_dir_path,
            mqtt_config=mqtt_config,
        )
        for device in devices
    ]
    return devices


def stress_test(test_config: TestConfig, mqtt_config: IoTCoreMQTTConfigType):
    # Setup working test directories
    temp_dir = tempfile.TemporaryDirectory()
    test_dir_path = test_config.test_dir or temp_dir.name
    if test_config.test_dir and test_config.make_dirs:
        os.makedirs(test_config.test_dir, exist_ok=True)

    # Authenticate
    base_url = get_base_url(test_config.environment)
    mytd2_client = Mytd2Client(
        base_url=f"https://api.{base_url}",
        environment=test_config.environment,
        use_test_credentials=True,
    )
    mytd2_client.login()
    if not mytd2_client.authenticated:
        raise Exception(
            "Could not authenticate with provided credentials. Please verify your inputs"
        )

    # Prepare devices
    devices = prepare_devices(
        test_config=test_config,
        mqtt_config=mqtt_config,
        client=mytd2_client,
        base_url=base_url,
        test_dir_path=test_dir_path,
    )

    counter = 0
    for event_data in get_events(input_file=test_config.input_file):
        counter += 1
        if counter % 20 == 0:
            print(f"Sending message: {counter}")

        for device in devices:
            device.publish(event_data)
        time.sleep(test_config.delay_interval)

    # Cleanup
    temp_dir.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="""Provision multiple devices and run a stress test using the input file provided.""",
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
        "--delay-interval",
        dest="delay_interval",
        type=int,
        default="10",
        help="Time (in seconds) to wait before sending next payload.",
    )
    parser.add_argument(
        "-n",
        "--n-devices",
        dest="n_devices",
        type=int,
        default="1",
        help="Number of devices.",
    )
    parser.add_argument(
        "--test-dir",
        dest="test_dir",
        type=str,
        default=None,
        help="Directory to store devices info (like provisioning). Mainly for debugging, temporary directory is used if"
        " this is not defined.",
    )
    parser.add_argument(
        "--make-dirs",
        dest="make_dirs",
        action="store_true",
        help="Make directories if not exist. Only applies when --test-dir is defined.",
    )
    parser.add_argument(
        "--ask-for-credentials",
        dest="ask_for_credentials",
        action="store_true",
        help="If true, the script will prompt for username and password (TODO).",
    )

    IoTCoreMQTTConfigBase.add_config_arguments(
        parser,
        group=True,
        group_title="MQTT Configuration Arguments",
        group_description="These options are required.",
    )

    _test_config: TestConfig = TestConfig(
        **{
            key: value
            for key, value in vars(parser.parse_args()).items()
            if not key.startswith("mqtt_")
        }
    )

    iot_core_config_class: typing.Type[IoTCoreMQTTConfigType] = (
        IoTCoreMQTTConfigDev
        if _test_config.environment == "dev"
        else IoTCoreMQTTConfigTest
    )

    _mqtt_config: IoTCoreMQTTConfigType = iot_core_config_class.get_config_from_args(
        parser.parse_args().__dict__
    )
    stress_test(test_config=_test_config, mqtt_config=_mqtt_config)
