import enum
import os
import typing

from cryptography import x509
from cryptography.hazmat._oid import NameOID
from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives import serialization, hashes
from cryptography.hazmat.primitives.asymmetric import rsa


def get_base_url(environment_key: typing.Literal["prod", "test", "dev"]):
    return "{}mytrafficdata2.com".format(
        f"{environment_key}." if environment_key != "prod" else ""
    )


class InputFileType(enum.Enum):
    RDP = "bin"
    JSON = "json"

    @staticmethod
    def get_input_file_type(filename: str) -> "InputFileType":
        extension = os.path.splitext(filename)[1][1:]
        return InputFileType(extension)


def get_rsa_key_pair(base_url):
    private_key = rsa.generate_private_key(
        public_exponent=65537, key_size=2048, backend=default_backend()
    )
    private_key_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.TraditionalOpenSSL,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("utf-8")

    public_key = private_key.public_key()
    public_key_pem = public_key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("utf-8")

    csr = (
        x509.CertificateSigningRequestBuilder()
        .subject_name(
            x509.Name(
                [
                    # Provide various details about who we are.
                    x509.NameAttribute(NameOID.COUNTRY_NAME, "DE"),
                    x509.NameAttribute(NameOID.STATE_OR_PROVINCE_NAME, ""),
                    x509.NameAttribute(NameOID.LOCALITY_NAME, ""),
                    x509.NameAttribute(
                        NameOID.ORGANIZATION_NAME,
                        "DataCollect Traffic Systems GmbH",
                    ),
                    x509.NameAttribute(NameOID.COMMON_NAME, f"{base_url}"),
                ]
            )
        )
        .sign(private_key, hashes.SHA256())
    )
    # Write our CSR out to disk.
    csr_pem = csr.public_bytes(encoding=serialization.Encoding.PEM).decode("utf-8")

    return private_key_pem, public_key_pem, csr_pem
