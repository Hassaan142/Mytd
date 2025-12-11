import datetime
import time
import typing
import urllib.parse

import requests
from django.conf import settings
from django.views.decorators.debug import sensitive_variables
from requests import Response

from measuring.configuration.exceptions import (
    MeasuringInstrumentTeltonikaOperationError,
)
from measuring.utils.datastructures import (
    InstrumentTeltonikaRMSInfo,
    TeltonikaRMSConnectInfo,
)


class TeltonikaClient:
    """
    Crude API Client for Teltonika operations
    TODO: -HAA: Should have static methods so client can be used without init?
    """

    _authorization_token: str
    _company_id: int = settings.TELTONIKA_RMS_COMPANY_ID

    _api_base_url: str = settings.TELTONIKA_RMS_BASE_API_URL
    _devices_endpoint = urllib.parse.urljoin(_api_base_url, "/api/devices/")
    _devices_remote_access_endpoint = urllib.parse.urljoin(
        _devices_endpoint, "remote-access/"
    )
    _devices_connect_endpoint = urllib.parse.urljoin(_devices_endpoint, "connect/")
    _status_endpoint = urllib.parse.urljoin(_api_base_url, "status/channel/")

    _registration_auto_credit = settings.TELTONIKA_RMS_AUTO_CREDIT
    _access_config_destination_ip = settings.TELTONIKA_RMS_DESTINATION_IP

    _connect_default_duration = 30 * 60

    @sensitive_variables(["_authorization_token"])
    def __init__(self):
        if not settings.TELTONIKA_RMS_PAT:
            raise MeasuringInstrumentTeltonikaOperationError(
                "RMS access token was not found. Please contact admin.",
                phase_error_code="access_token_not_found",
            )

        self._authorization_token = "Bearer {}".format(settings.TELTONIKA_RMS_PAT)

    def _get_rms_headers(self):
        return {
            "Content-Type": "application/json",
            "Authorization": self._authorization_token,
        }

    @staticmethod
    def _response_was_ok(response: Response, error_code="operation_failed"):
        if not response.ok:
            raise MeasuringInstrumentTeltonikaOperationError(
                "RMS: {} ({})".format(
                    response.json()["errors"][0]["message"],
                    response.json()["errors"][0]["code"],
                ),
                phase_error_code=error_code,
                rms_error_code=response.json()["errors"][0]["code"],
            )

    @sensitive_variables(["headers"])
    def teltonika_rms_request(
        self, url: str, method: str = "get", retries=0, **request_kwargs
    ) -> Response:
        headers = self._get_rms_headers()
        if request_kwargs.get("headers"):
            headers = {**headers, **request_kwargs.get("headers")}
            del request_kwargs["headers"]

        response: Response = getattr(requests, method.lower())(
            url=url, headers=headers, **request_kwargs
        )

        if 500 <= response.status_code < 600:
            if retries <= 3:
                self.teltonika_rms_request(
                    url=url, method=method, retries=retries + 1, **request_kwargs
                )
            else:
                raise MeasuringInstrumentTeltonikaOperationError(
                    f"Maximum retries reached. Last status code: {response.status_code}"
                )

        return response

    def _get_gateway_device_information(
        self, serial: str = None, device_id: str = None, attributes: list = None
    ):
        """
        Get device information using its serial or device_id. Prioritizes device_id and returns
        None if neither is provided.

        :param serial: RMS Gateway device serial
        :param device_id: RMS Gateway device ID
        :param attributes: Attributes to get

        :return: RMS device information or None if not found
        """
        # Set defaults
        if not attributes:
            attributes = ["id", "serial"]

        params = {"fields": ",".join(attributes), "limit": 5}
        if not device_id:
            params["q"] = serial

        get_device_response = self.teltonika_rms_request(
            url=urllib.parse.urljoin(
                self._devices_endpoint, f"{device_id}/" if device_id else ""
            ),
            params=params,
        )

        self._response_was_ok(get_device_response, error_code="device_not_found")
        if device_id:
            return get_device_response.json().get("data")
        else:
            rms_devices: typing.List[typing.Dict] = get_device_response.json().get(
                "data", []
            )
            for rms_device in rms_devices:
                if rms_device.get("serial") == serial:
                    return rms_device

    def _get_status(
        self, channel: str, key: str = None
    ) -> typing.Union[typing.List[typing.Dict], typing.Dict]:
        """
        Get status logs from the provided channel.

        :param channel: Channel ID
        :return: Channel logs as List if key is provided or only one key in data else the
        entire data dict with multiple keys in some cases
        """
        status_response = self.teltonika_rms_request(
            url=urllib.parse.urljoin(self._status_endpoint, channel)
        )
        if not status_response.ok:
            return []

        data: dict = status_response.json().get("data", {})

        if key and key in data:
            return data[key]
        if len(data) == 1:
            return next(iter(data.values()))
        return data

    def register_device_with_rms(
        self, teltonika_rms_info: InstrumentTeltonikaRMSInfo
    ) -> str:
        """
        Provision Argos device in RMS using its Gateway information

        :param teltonika_rms_info: InstrumentTeltonikaRMSInfo Object from provisioning request
        :return: registration ID of registered Gateway device or None. (Will raise exception if device ID could
        not be determined
        """

        # Does the device already exist in RMS database?
        try:
            active_rms_device = self._get_gateway_device_information(
                serial=teltonika_rms_info.serial,
                attributes=["id", "serial", "description"],
            )
        except MeasuringInstrumentTeltonikaOperationError:
            active_rms_device = None

        if active_rms_device:
            raise MeasuringInstrumentTeltonikaOperationError(
                f"Gateway device with provided serial already exists.",
                phase_error_code="device_already_registered",
            )

        data = {
            "company_id": self._company_id,
            "device_series": teltonika_rms_info.device_series.value,
            "serial": teltonika_rms_info.serial,
            "mac": teltonika_rms_info.mac,
            "imei": teltonika_rms_info.imei,
            "name": teltonika_rms_info.name,
            "auto_credit_enable": self._registration_auto_credit,
            "password_confirmation": teltonika_rms_info.password,
        }
        response = self.teltonika_rms_request(
            url=self._devices_endpoint,
            method="POST",
            json={"data": [data]},
        )

        self._response_was_ok(response, error_code="register_device_failed")

        for retry_counter in range(0, 3):
            time.sleep(2)
            active_rms_device = self._get_gateway_device_information(
                serial=teltonika_rms_info.serial
            )
            if active_rms_device:
                return active_rms_device.get("id")

        raise MeasuringInstrumentTeltonikaOperationError(
            f"RMS Device not found with given serial.",
            phase_error_code="get_registered_device_failed",
        )

    def _get_access_configurations(
        self, device_id: str, ui_config_name: str, ssh_config_name: str
    ) -> typing.Tuple[int, int]:
        get_access_configurations_response = self.teltonika_rms_request(
            url=self._devices_remote_access_endpoint, params={"device_id": device_id}
        )
        self._response_was_ok(
            get_access_configurations_response,
            error_code="get_access_configurations_failed",
        )
        access_configurations = get_access_configurations_response.json().get(
            "data", []
        )

        ui_config_id = ssh_config_id = None
        for access_configuration in access_configurations:
            access_configuration_name = access_configuration.get("name")
            if access_configuration_name == ui_config_name:
                ui_config_id = access_configuration.get("id")
            if access_configuration_name == ssh_config_name:
                ssh_config_id = access_configuration.get("id")

        return ui_config_id, ssh_config_id

    def setup_rms_access_configuration(
        self,
        device_id: str,
        argos_serial: str,
        destination_ip_address: str = _access_config_destination_ip,
        check_already_exists=False,
    ):
        """
        Register access configurations for given device id.

        :param device_id: Teltonika device ID to register config to
        :param argos_serial: Serial of Argos device
        :param destination_ip_address: Static address to destination (Gateway->ARGOS)
        :param check_already_exists: Check if the configuration already exists before trying to create one

        :return: Connection URL
        """
        rms_device: typing.Optional[dict] = self._get_gateway_device_information(
            device_id=device_id, attributes=["connection_state", "wan_state"]
        )

        # Is device connected to the internet?
        device_connection_state = rms_device.get("connection_state")
        device_wan_state = rms_device.get("wan_state")
        if (
            not device_connection_state
            or device_connection_state.lower() != "connected"
        ):
            raise MeasuringInstrumentTeltonikaOperationError(
                f"Device is not connected to the internet.",
                phase_error_code="device_not_connected",
            )
        # Is device connected in mobile state?
        if not device_wan_state or device_wan_state.lower() != "mobile":
            # Ethernet connection causes error
            # Unless port forwarding on the internet router is set up which is unlikely
            # TODO: -HAA: Maybe we can have an option to force-supress this?
            raise MeasuringInstrumentTeltonikaOperationError(
                f"Device is not connected to the internet via mobile.",
                phase_error_code="device_not_connected_via_mobile",
            )

        ui_config_name = "ARGOS-{}-UI".format(argos_serial)
        ssh_config_name = "ARGOS-{}-SSH".format(argos_serial)
        ui_config_id = ssh_config_id = None
        # Check if connection configurations already exist
        if check_already_exists:
            ui_config_id, ssh_config_id = self._get_access_configurations(
                device_id, ui_config_name, ssh_config_name
            )
            if ui_config_id and ssh_config_id:
                return ui_config_id, ssh_config_id

        create_access_configuration_data = []
        if not ui_config_id:
            create_access_configuration_data.append(
                {
                    "device_id": device_id,
                    "name": ui_config_name,
                    "destination_ip": destination_ip_address,
                    "destination_port": "443",
                    "protocol": "https",
                    "credentials_required": True,
                }
            )
        if not ssh_config_id:
            create_access_configuration_data.append(
                {
                    "device_id": device_id,
                    "name": ssh_config_name,
                    "destination_ip": destination_ip_address,
                    "destination_port": "22",
                    "protocol": "ssh",
                    "credentials_required": True,
                }
            )
        create_access_configuration_response = self.teltonika_rms_request(
            url=self._devices_remote_access_endpoint,
            method="POST",
            json={"data": create_access_configuration_data},
        )
        self._response_was_ok(
            create_access_configuration_response,
            error_code="create_access_configuration_failed",
        )

        ui_config_id = None
        ssh_config_id = None
        for retry_counter in range(0, 3):
            time.sleep(2)
            ui_config_id, ssh_config_id = self._get_access_configurations(
                device_id, ui_config_name, ssh_config_name
            )
            if ui_config_id and ssh_config_id:
                return ui_config_id, ssh_config_id

        if not ssh_config_id and not ui_config_id:
            raise MeasuringInstrumentTeltonikaOperationError(
                f"Created configurations not found.",
                phase_error_code="access_configuration_creation_failed",
            )

    def _get_connect_sessions(
        self, access_config_id: str
    ) -> typing.Optional[typing.List]:
        get_connect_sessions_response = self.teltonika_rms_request(
            url=urllib.parse.urljoin(
                urllib.parse.urljoin(
                    self._devices_connect_endpoint, f"{access_config_id}/"
                ),
                "sessions/",
            )
        )

        try:
            self._response_was_ok(
                get_connect_sessions_response, error_code="get_connect_sessions_failed"
            )
        except MeasuringInstrumentTeltonikaOperationError:
            return []

        return get_connect_sessions_response.json().get("data", [])

    def create_connection_to_rms_access_configuration(
        self,
        access_config_id: str,
        duration=_connect_default_duration,
        check_already_exists=False,
    ) -> TeltonikaRMSConnectInfo:
        """
        Create RMC Connect Connection against give access configuration.

        :param access_config_id: RMS Access configuration ID to crate RMS Connection against
        :param duration: Time in seconds for the connection
        :param check_already_exists: Check if the Connection already exists before trying to create one

        :return: Connection URL
        """
        if check_already_exists:
            sessions = self._get_connect_sessions(access_config_id)

            for session in sessions:
                if session.get("active") == 1:
                    # noinspection PyArgumentList
                    connect = TeltonikaRMSConnectInfo(
                        connect_url=session.get("url"),
                        end_time_s_since_epoch=session.get("end_time"),
                    )
                    if connect.connect_still_valid:
                        return connect

        create_connection_response = self.teltonika_rms_request(
            url=urllib.parse.urljoin(
                self._devices_connect_endpoint, f"{access_config_id}/"
            ),
            method="post",
            json={"duration": duration},
        )
        self._response_was_ok(create_connection_response, "create_connection_failed")

        status_channel = create_connection_response.json().get("meta").get("channel")
        if status_channel:
            for retry_counter in range(0, 7):
                time.sleep(2)
                status_messages = self._get_status(status_channel)
                print(status_messages)
                if not status_messages:
                    continue

                last_message = status_messages[-1]
                current_status = last_message.get("status")
                # Check last status message for known statusses
                if current_status == "pending":
                    continue
                if current_status == "completed":
                    # noinspection PyArgumentList
                    return TeltonikaRMSConnectInfo(
                        connect_url=last_message.get("link"),
                        end_time_s_since_epoch=(
                            datetime.datetime.now()
                            + datetime.timedelta(seconds=duration)
                        ).timestamp(),
                    )
                if current_status == "warning":
                    raise MeasuringInstrumentTeltonikaOperationError(
                        "Create Connection Failed - RMS: {}- {}".format(
                            last_message.get("status"), last_message.get("value")
                        ),
                        phase_error_code="create_connection_failed",
                    )
                if current_status == "error":
                    raise MeasuringInstrumentTeltonikaOperationError(
                        f"Create Connection Failed - RMS: {last_message.get('value')}",
                        phase_error_code="create_connection_failed",
                    )

        raise MeasuringInstrumentTeltonikaOperationError(
            f"Created connection didn't return link",
            phase_error_code="create_connection_link_not_reported",
        )

    def unregister_device(
        self,
        device_id: str,
    ):
        unregister_device_response = self.teltonika_rms_request(
            url=self._devices_endpoint,
            method="DELETE",
            json={"device_id": [device_id]},
        )
        self._response_was_ok(unregister_device_response, "delete_device_failed")

        success_detail = unregister_device_response.json().get("success")
        if success_detail:
            status_channel = (
                unregister_device_response.json().get("meta").get("channel")
            )
            if status_channel:
                for retry_counter in range(0, 7):
                    time.sleep(2)
                    status_messages = self._get_status(status_channel, device_id)
                    if not status_messages:
                        continue

                    last_message = status_messages[-1]
                    current_status = last_message.get("status")
                    # Check last status message for known statusses
                    if current_status == "pending":
                        continue
                    if current_status == "completed":
                        return
                    if current_status == "warning":
                        raise MeasuringInstrumentTeltonikaOperationError(
                            "Could not Unregister Device - RMS: {}- {}".format(
                                last_message.get("status"), last_message.get("value")
                            ),
                            phase_error_code="device_unregister_failed",
                        )
                    if current_status == "error":
                        raise MeasuringInstrumentTeltonikaOperationError(
                            f"Could not Unregister Device - RMS: {last_message.get('value')}",
                            phase_error_code="device_unregister_failed",
                        )

        fail_status = unregister_device_response.json().get("errors")
        raise MeasuringInstrumentTeltonikaOperationError(
            fail_status.get("message", "Could not Unregister Device"),
            phase_error_code=fail_status.get("code", "device_unregister_failed"),
        )
