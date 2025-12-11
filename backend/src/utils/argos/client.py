import base64
from Crypto.Hash import SHA256
from Crypto.PublicKey import RSA
from Crypto.Signature import pss
from django.utils import timezone


def get_signed_headers(serial, device_private_key, host, uri, method):
    now = timezone.now()
    plain_authorization = "{};{};{};{};{}".format(method, uri, host, serial, now)
    auth_header = "ARGOS {}".format(
        sign_message(plain_authorization, device_private_key)
    )
    return {"Date": str(now), "Device-Serial": serial, "Authorization": auth_header}


def sign_message(message, private_key):
    message = message.encode()
    key = RSA.import_key(private_key)
    h = SHA256.new(message)
    signature = pss.new(key).sign(h)
    return base64.b64encode(signature).decode("utf-8")
