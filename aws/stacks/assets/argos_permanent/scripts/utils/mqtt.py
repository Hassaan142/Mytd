import ssl
from time import sleep

from paho.mqtt import client as mqtt
from paho.mqtt.client import (
    MQTTMessageInfo,
    MQTT_ERR_PAYLOAD_SIZE,
    MQTT_ERR_SUCCESS,
    Client,
)

from scripts.utils.args_parsers import IoTCoreMQTTConfigType


def on_connect(client, userdata, flags, rc):
    """
    Callback called when connected
    """
    print("Connected with reason code " + str(rc))


# Note: Callbacks will only work if the loop interface in paho is used
def on_disconnect(client, userdata, rc):
    """
    Callback called when disconnected
    """
    if rc != 0:
        print(f"Unexpected disconnection. Reason Code: {rc}")


def setup_mqtt_client(mqtt_config, client_id: str, tls=None):
    client = mqtt.Client(client_id=client_id)
    keep_alive = mqtt_config.keep_alive
    if mqtt_config.iot_core_enabled is True and tls is not None:
        client.tls_set(
            ca_certs=tls["ca_certs"],
            certfile=tls["certfile"],
            keyfile=tls["keyfile"],
            cert_reqs=tls["cert_reqs"],
            tls_version=ssl.PROTOCOL_TLSv1_2,
            ciphers=None,
        )
        client.tls_insecure_set(False)
        # keepalive doesn't work in IoT core
        keep_alive = None

    if mqtt_config.username and mqtt_config.password:
        client.username_pw_set(mqtt_config.username, mqtt_config.password)

    # registering callbacks
    client.on_connect = on_connect
    client.on_disconnect = on_disconnect

    # connecting
    if mqtt_config.qos > 0:
        client.loop_start()

    if keep_alive is None:
        client.connect(host=mqtt_config.host, port=mqtt_config.port)
        # Removing this sleep causes the message to be sent before the client is ready?
        # Makes not sense
        sleep(3)
    else:
        client.connect(
            host=mqtt_config.host, port=mqtt_config.port, keepalive=keep_alive
        )

    return client


def prepare_mqtt(
    mqtt_config: IoTCoreMQTTConfigType,
    device_cert_file: str,
    device_private_key_file: str,
    client_id: str,
):
    tls = None
    if mqtt_config.iot_core_enabled is True:
        tls = {
            "ca_certs": mqtt_config.aws_ca_cert_file,
            "certfile": device_cert_file,
            "keyfile": device_private_key_file,
            "cert_reqs": ssl.CERT_REQUIRED,
        }

    return setup_mqtt_client(mqtt_config=mqtt_config, client_id=client_id, tls=tls)


class MqttMessageSender:
    def __init__(self, client: mqtt.Client, topic_template, qos):
        self.client: Client = client
        self.topic_template: str = topic_template
        self.qos: int = qos

    def _publish_payload(self, payload: bytes, topic):
        if self.qos > 2:
            raise ValueError("QoS cannot be greater than 2")
        rc: MQTTMessageInfo = self.client.publish(
            payload=payload, topic=topic, qos=self.qos
        )
        rc.wait_for_publish(timeout=30)
        if rc[0] == MQTT_ERR_PAYLOAD_SIZE:
            raise ValueError("MQTT Message max size reached")

        elif rc[0] != MQTT_ERR_SUCCESS:
            # Checking if message got published successfully
            print(f"Message Failed to publish. Reason Code: {rc}")
        else:
            print("Message successfully published: {}".format(rc.is_published()))

    def publish_event_message(
        self, proto_event_str: bytes, device_id: str, measurement_id: str, **_
    ):
        self._publish_payload(
            payload=proto_event_str,
            topic=self.topic_template.format(device_id, measurement_id),
        )
