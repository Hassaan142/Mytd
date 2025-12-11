import json

from measuring.models import MeasuringInstrument
from measuring.utils.argos.encryption import decrypt_and_verify_data


def get_decrypted_key_data(
    measuring_instrument: MeasuringInstrument, key, signature, as_dict=False
):
    """
    Takes device serial, key, and signature to determine and return decrypted key content. In the start, it will just
    be a password, more information could be added to the key later.

    :param measuring_instrument: Serial of the device
    :param key: Key in the measurement.argos file
    :param signature: Signature in the measurement.argos file
    :param as_dict: Whether to return the content as plain string or a json object
    :return: decrypted key content as str or json-format dict depending on as_dict argument
    """
    content = decrypt_and_verify_data(
        key,
        signature,
        measuring_instrument.device_public_key,
        measuring_instrument.server_private_key,
    )

    if as_dict:
        if content.startswith(("{", "[")):
            return {
                "content": json.loads(content),
            }
        else:  # Probably only password
            return {"content": content}
    else:
        return content
