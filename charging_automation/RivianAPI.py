# Rivian API wrapper

import logging
import os
import json
import requests
from datetime import datetime

logger = logging.getLogger(__name__)


class RivianAPI:
    GATEWAY_URL = 'https://rivian.com/api/gql/gateway/graphql'
    CHARGING_URL = 'https://rivian.com/api/gql/chrg/user/graphql'
    AMPS_MAX = 48
    AMPS_MIN = 8

    def __init__(self, config, session_file):
        self.config = config
        self.session_file = session_file
        self.app_session_token = None
        self.user_session_token = None
        self.csrf_token = None
        self.vehicle_id = None
        self.charging_status = None
        self.battery_level = None
        self.login()
        self.init_vehicle_info()

    def init_session(self):
        # Getting CSRF token
        logger.info('Initializing new Rivian session...')
        request = {
            "operationName": "CreateCSRFToken",
            "variables": [],
            "query": "mutation CreateCSRFToken { createCsrfToken { __typename csrfToken appSessionToken } }"
        }
        headers = {'Content-Type': 'application/json'}
        response = requests.post(self.GATEWAY_URL, headers=headers, json=request)

        if response.status_code != 200:
            logger.error('Failed to make GraphQL request: {}'.format(response.text))
            return

        data = response.json()
        self.csrf_token = data['data']['createCsrfToken']['csrfToken']
        self.app_session_token = data['data']['createCsrfToken']['appSessionToken']

        username = self.config.rivian_user
        password = self.config.rivian_pass

        request = {
            "operationName": "Login",
            "variables": {
                "email": username,
                "password": password
            },
            "query": "mutation Login($email: String!, $password: String!) { login(email: $email, password: $password) { __typename ... on MobileLoginResponse { accessToken refreshToken userSessionToken } ... on MobileMFALoginResponse { otpToken } } }"
        }
        headers = {
            'a-sess': self.app_session_token,
            'csrf-token': self.csrf_token,
            'apollographql-client-name': 'com.rivian.android.consumer'
        }
        response = requests.post(self.GATEWAY_URL, headers=headers, json=request)

        if response.status_code != 200:
            logger.error('Failed to make GraphQL request: {}'.format(response.text))
            return

        data = response.json()
        self.user_session_token = data['data']['login']['userSessionToken']
        logger.info('Rivian session initialized')

    def init_user_info(self):
        if not self.app_session_token:
            return False

        logger.info('Loading Rivian user data...')
        request = {
            # ... (keep your existing massive GraphQL query string here) ...
            "operationName": "getUserInfo",
            "variables": {},
            "query": "query getUserInfo { currentUser { __typename id firstName lastName email address { __typename country } vehicles { __typename id name owner roles vin vas { __typename vasVehicleId vehiclePublicKey } vehicle { __typename model mobileConfiguration { __typename trimOption { __typename optionId optionName } exteriorColorOption { __typename optionId optionName } interiorColorOption { __typename optionId optionName } } vehicleState { __typename supportedFeatures { __typename name status } } otaEarlyAccessStatus } settings { __typename name { __typename value } } } enrolledPhones { __typename vas { __typename vasPhoneId publicKey } enrolled { __typename deviceType deviceName vehicleId identityId shortName } } pendingInvites { __typename id invitedByFirstName role status vehicleId vehicleModel email } } }"
        }

        headers = {
            'a-sess': self.app_session_token,
            'u-sess': self.user_session_token,
            'csrf-token': self.csrf_token,
            'apollographql-client-name': 'com.rivian.android.consumer'
        }

        response = requests.post(self.GATEWAY_URL, headers=headers, json=request)

        if response.status_code != 200:
            return False
            
        data = response.json()
        
        # --- PROPER FIX: Safely traverse the dictionary ---
        try:
            # Use .get() to avoid KeyErrors, and check if currentUser actually exists
            current_user = data.get('data', {}).get('currentUser')
            if not current_user:
                logger.warning('Rivian returned 200 OK, but currentUser is missing (Token likely expired).')
                return False
                
            vehicles = current_user.get('vehicles', [])
            if not vehicles or len(vehicles) == 0:
                logger.warning('Rivian returned user data, but no vehicles were found.')
                return False
                
            self.vehicle_id = vehicles[0]['id']
            logger.info('Rivian user data loaded')
            return True
            
        except Exception as e:
            logger.error(f'Failed to parse Rivian user data: {e}')
            return False

    def init_vehicle_info(self):
        logger.info('Loading Rivian vehicle data...')

        request = {
            "operationName": "GetVehicleState",
            "variables": {
                "vehicleID": self.vehicle_id
            },
            "query": "query GetVehicleState($vehicleID: String!) { vehicleState(id: $vehicleID) { __typename gnssLocation { __typename latitude longitude timeStamp } alarmSoundStatus { __typename timeStamp value } timeToEndOfCharge { __typename timeStamp value } doorFrontLeftLocked { __typename timeStamp value } doorFrontLeftClosed { __typename timeStamp value } doorFrontRightLocked { __typename timeStamp value } doorFrontRightClosed { __typename timeStamp value } doorRearLeftLocked { __typename timeStamp value } doorRearLeftClosed { __typename timeStamp value } doorRearRightLocked { __typename timeStamp value } doorRearRightClosed { __typename timeStamp value } windowFrontLeftClosed { __typename timeStamp value } windowFrontRightClosed { __typename timeStamp value } windowFrontLeftCalibrated { __typename timeStamp value } windowFrontRightCalibrated { __typename timeStamp value } windowRearLeftCalibrated { __typename timeStamp value } windowRearRightCalibrated { __typename timeStamp value } closureFrunkLocked { __typename timeStamp value } closureFrunkClosed { __typename timeStamp value } gearGuardLocked { __typename timeStamp value } closureLiftgateLocked { __typename timeStamp value } closureLiftgateClosed { __typename timeStamp value } windowRearLeftClosed { __typename timeStamp value } windowRearRightClosed { __typename timeStamp value } closureSideBinLeftLocked { __typename timeStamp value } closureSideBinLeftClosed { __typename timeStamp value } closureSideBinRightLocked { __typename timeStamp value } closureSideBinRightClosed { __typename timeStamp value } closureTailgateLocked { __typename timeStamp value } closureTailgateClosed { __typename timeStamp value } closureTonneauLocked { __typename timeStamp value } closureTonneauClosed { __typename timeStamp value } wiperFluidState { __typename timeStamp value } powerState { __typename timeStamp value } batteryHvThermalEventPropagation { __typename timeStamp value } vehicleMileage { __typename timeStamp value } brakeFluidLow { __typename timeStamp value } gearStatus { __typename timeStamp value } tirePressureStatusFrontLeft { __typename timeStamp value } tirePressureStatusValidFrontLeft { __typename timeStamp value } tirePressureStatusFrontRight { __typename timeStamp value } tirePressureStatusValidFrontRight { __typename timeStamp value } tirePressureStatusRearLeft { __typename timeStamp value } tirePressureStatusValidRearLeft { __typename timeStamp value } tirePressureStatusRearRight { __typename timeStamp value } tirePressureStatusValidRearRight { __typename timeStamp value } batteryLevel { __typename timeStamp value } chargerState { __typename timeStamp value } batteryLimit { __typename timeStamp value } remoteChargingAvailable { __typename timeStamp value } batteryHvThermalEvent { __typename timeStamp value } rangeThreshold { __typename timeStamp value } distanceToEmpty { __typename timeStamp value } otaAvailableVersionNumber { __typename timeStamp value } otaAvailableVersionWeek { __typename timeStamp value } otaAvailableVersionYear { __typename timeStamp value } otaCurrentVersionNumber { __typename timeStamp value } otaCurrentVersionWeek { __typename timeStamp value } otaCurrentVersionYear { __typename timeStamp value } otaDownloadProgress { __typename timeStamp value } otaInstallDuration { __typename timeStamp value } otaInstallProgress { __typename timeStamp value } otaInstallReady { __typename timeStamp value } otaInstallTime { __typename timeStamp value } otaInstallType { __typename timeStamp value } otaStatus { __typename timeStamp value } otaCurrentStatus { __typename timeStamp value } cabinClimateInteriorTemperature { __typename timeStamp value } cabinPreconditioningStatus { __typename timeStamp value } cabinPreconditioningType { __typename timeStamp value } petModeStatus { __typename timeStamp value } petModeTemperatureStatus { __typename timeStamp value } cabinClimateDriverTemperature { __typename timeStamp value } gearGuardVideoStatus { __typename timeStamp value } gearGuardVideoMode { __typename timeStamp value } gearGuardVideoTermsAccepted { __typename timeStamp value } defrostDefogStatus { __typename timeStamp value } steeringWheelHeat { __typename timeStamp value } seatFrontLeftHeat { __typename timeStamp value } seatFrontRightHeat { __typename timeStamp value } seatRearLeftHeat { __typename timeStamp value } seatRearRightHeat { __typename timeStamp value } chargerStatus { __typename timeStamp value } seatFrontLeftVent { __typename timeStamp value } seatFrontRightVent { __typename timeStamp value } chargerDerateStatus { __typename timeStamp value } driveMode { __typename timeStamp value } } }"
        }
        headers = {
            'a-sess': self.app_session_token,
            'u-sess': self.user_session_token,
            'csrf-token': self.csrf_token,
            'apollographql-client-name': 'com.rivian.android.consumer'
        }
        response = requests.post(self.GATEWAY_URL, headers=headers, json=request)

        if response.status_code != 200:
            logger.error('Failed to make GraphQL request: {}'.format(response.text))
            return

        data = response.json()

        vehicle_state = (data.get('data') or {}).get('vehicleState')
        if not vehicle_state or vehicle_state.get('chargerStatus') is None:
            logger.info('Rivian vehicle data missing — might be in service mode')
            return

        self.charging_status = vehicle_state['chargerStatus']['value']
        self.battery_level = vehicle_state['batteryLevel']['value']
        logger.info('Rivian vehicle data loaded')

    def login(self):
        # check stored session first
        if os.path.exists(self.session_file):
            logger.info('Rivian session found')
            with open(self.session_file) as f:
                data = json.load(f)
                self.app_session_token = data['appSessionToken']
                self.user_session_token = data['userSessionToken']
                self.csrf_token = data['csrfToken']

        # if connection fails, reinitialize
        if not self.init_user_info():
            self.init_session()
            if self.init_user_info():
                # store session for future use
                logger.info('Persisting Rivian session')
                with open(self.session_file, 'w') as f:
                    session_json = {
                        'appSessionToken': self.app_session_token,
                        'userSessionToken': self.user_session_token,
                        'csrfToken': self.csrf_token
                    }
                    json.dump(session_json, f)

    def is_charging(self):
        return self.charging_status == 'chrgr_sts_connected_charging'

    def is_charger_connected(self):
        return self.charging_status in ['chrgr_sts_connected_charging', 'chrgr_sts_connected_no_chrg']

    def get_battery_level(self):
        return self.battery_level

    def get_cached_battery_level(self):
        """Return the last-known battery level.

        RivianAPI does not persist a cache across cycles (unlike TeslaAPI),
        so this returns whatever the most recent init_vehicle_info() read.
        Returns None if no read has succeeded yet.
        """
        return self.battery_level

    def get_current_schedules(self):
        request = {
            "operationName": "GetChargingSchedule",
            "variables": {
                "vehicleId": self.vehicle_id
            },
            "query": "query GetChargingSchedule($vehicleId: String!) { getVehicle(id: $vehicleId) { chargingSchedules { startTime duration location { latitude longitude } amperage enabled weekDays } } }"
        }
        headers = {
            'a-sess': self.app_session_token,
            'u-sess': self.user_session_token,
            'csrf-token': self.csrf_token,
            'apollographql-client-name': 'com.rivian.android.consumer'
        }
        response = requests.post(self.GATEWAY_URL, headers=headers, json=request)

        if response.status_code != 200:
            logger.error('Failed to make GraphQL request: {}'.format(response.text))
            return None

        data = response.json()
        return data['data']['getVehicle']['chargingSchedules']

    def get_current_schedule_amp(self):
        schedules = self.get_current_schedules()
        if not schedules:
            return 0
        return schedules[0].get('amperage', 0)

    def set_schedule_custom(self, amps=AMPS_MAX, current_schedules=None, force=False):
        new_schedule = {
                "startTime": 0,
                "duration": 1440, # 24-hour window
                "location": {},
                "enabled": True,
                "weekDays": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
            }

        if amps == 0:
            # Command the vehicle to draw 0A. The Rivian app stops an active
            # session by setting amperage=0 with the schedule still enabled;
            # merely disabling the schedule does NOT terminate a running
            # session.
            new_schedule["enabled"] = True
            new_schedule["amperage"] = 0
        else:
            new_schedule["enabled"] = True
            new_schedule["amperage"] = int(amps)

        if current_schedules is None:
            current_schedules = self.get_current_schedules()

        # Safely copy the location from the existing schedule
        if current_schedules and len(current_schedules) > 0:
            new_schedule["location"] = current_schedules[0].get("location", {})

        logger.info('Schedule to be set: {}'.format(new_schedule))

        # Don't make unnecessary updates — unless forced. A forced update is
        # required to actually stop an in-progress session: if the schedule is
        # already disabled, skipping the mutation leaves the car charging.
        if not force and current_schedules and len(current_schedules) > 0 and new_schedule == current_schedules[0]:
            logger.info('No change to the charging schedule. Not updating')
            return

        self.set_charging_schedule(new_schedule)

    def set_schedule_default(self):
        self.set_schedule_custom()

    def set_schedule_off(self, force=False):
        self.set_schedule_custom(amps=0, force=force)

    def set_schedule_amps(self, amps, current_schedules=None):
        self.set_schedule_custom(amps=amps, current_schedules=current_schedules)

    def set_charging_schedule(self, schedule):
        logger.info('Updating charging schedule: {}'.format(schedule))
        request = {
            "operationName": "SetChargingSchedule",
            "variables": {
                "vehicleId": self.vehicle_id,
                "chargingSchedules": [schedule]
            },
            "query": "mutation SetChargingSchedule($vehicleId: String!, $chargingSchedules: [InputChargingSchedule!]!) { setChargingSchedules(vehicleId: $vehicleId, chargingSchedules: $chargingSchedules) { success } }"
        }
        headers = {
            'a-sess': self.app_session_token,
            'u-sess': self.user_session_token,
            'csrf-token': self.csrf_token,
            'apollographql-client-name': 'com.rivian.android.consumer'
        }
        response = requests.post(self.GATEWAY_URL, headers=headers, json=request)

        if response.status_code == 200:
            logger.info('Charging schedule updated')
        else:
            logger.error('Failed to make GraphQL request: {}'.format(response.text))

    # Candidate mutations for stopping an in-progress charging session.
    # The Rivian API is undocumented and the exact mutation name/endpoint has
    # changed over time, so we try each candidate in order and log the result.
    # Once we know which one the API accepts, the rest can be removed.
    _STOP_CANDIDATES = (
        # (endpoint, operationName, query, variables)
        (
            'CHARGING_URL',
            'SetChargingSession',
            "mutation SetChargingSession($vehicleId: String!) { "
            "setChargingSession(vehicleId: $vehicleId, "
            "chargingSession: { enabled: false }) { success } }",
            lambda vid: {"vehicleId": vid},
        ),
        (
            'GATEWAY_URL',
            'SetVehicleCharging',
            "mutation SetVehicleCharging($vehicleId: String!, $enabled: Boolean!) { "
            "setVehicleCharging(vehicleId: $vehicleId, enabled: $enabled) { success } }",
            lambda vid: {"vehicleId": vid, "enabled": False},
        ),
        (
            'GATEWAY_URL',
            'StopCharging',
            "mutation StopCharging($vehicleId: String!) { "
            "stopCharging(vehicleId: $vehicleId) { success } }",
            lambda vid: {"vehicleId": vid},
        ),
        (
            'CHARGING_URL',
            'StopCharging',
            "mutation StopCharging($vehicleId: String!) { "
            "stopCharging(vehicleId: $vehicleId) { success } }",
            lambda vid: {"vehicleId": vid},
        ),
    )

    def _introspect_mutations(self, url, label):
        """Log every mutation on `url` whose name mentions charging/session.

        Diagnostic helper: the Rivian API is undocumented, so we ask the schema
        directly instead of guessing mutation names.
        """
        query = (
            "query IntrospectMutations { __schema { mutationType { fields { "
            "name args { name type { name kind ofType { name kind } } } } } } }"
        )
        headers = {
            'a-sess': self.app_session_token,
            'u-sess': self.user_session_token,
            'csrf-token': self.csrf_token,
            'apollographql-client-name': 'com.rivian.android.consumer'
        }
        try:
            response = requests.post(url, headers=headers,
                                     json={"query": query})
        except requests.RequestException as e:
            logger.warning('Introspection of %s failed: %s', label, e)
            return
        logger.info('Introspection %s: status=%s', label, response.status_code)
        try:
            payload = response.json()
        except ValueError:
            logger.info('Introspection %s body: %s', label, response.text)
            return
        if payload.get('errors'):
            logger.info('Introspection %s errors: %s', label, payload['errors'])
            return
        fields = (((payload.get('data') or {}).get('__schema') or {})
                  .get('mutationType') or {}).get('fields') or []
        interesting = [
            f for f in fields
            if 'charg' in f['name'].lower() or 'session' in f['name'].lower()
        ]
        logger.info('Introspection %s: %d mutations, %d charging-related: %s',
                    label, len(fields), len(interesting),
                    [f['name'] for f in interesting])
        for f in interesting:
            logger.info('  %s(%s)', f['name'],
                        ', '.join(a['name'] for a in f.get('args') or []))

    def _try_stop_candidate(self, endpoint_attr, operation_name, query, variables_fn):
        """POST one candidate stop mutation. Returns True if the API accepted it."""
        url = getattr(self, endpoint_attr)
        headers = {
            'a-sess': self.app_session_token,
            'u-sess': self.user_session_token,
            'csrf-token': self.csrf_token,
            'apollographql-client-name': 'com.rivian.android.consumer'
        }
        request = {
            'operationName': operation_name,
            'variables': variables_fn(self.vehicle_id),
            'query': query,
        }
        try:
            response = requests.post(url, headers=headers, json=request)
        except requests.RequestException as e:
            logger.info('Stop candidate %s/%s failed: %s',
                        endpoint_attr, operation_name, e)
            return False
        if response.status_code != 200:
            logger.info('Stop candidate %s/%s rejected: status=%s',
                        endpoint_attr, operation_name, response.status_code)
            return False
        try:
            payload = response.json()
        except ValueError:
            logger.info('Stop candidate %s/%s returned non-JSON body',
                        endpoint_attr, operation_name)
            return False
        if payload.get('errors'):
            logger.info('Stop candidate %s/%s errors: %s',
                        endpoint_attr, operation_name, payload['errors'])
            return False
        logger.info('Stop candidate %s/%s accepted', endpoint_attr, operation_name)
        return True

    def charge_stop(self):
        """Stop an in-progress Rivian charging session.

        The charging schedule only governs *future* scheduled charging; it does
        NOT terminate a session that is already running (setting amperage=0 on
        the schedule leaves the car drawing full power). The Rivian API is
        undocumented and disables GraphQL introspection in production, so we
        try each candidate stop mutation in turn and log which one the API
        accepts. If none succeed, we fall back to forcing the schedule off.
        """
        logger.info('Stopping Rivian charging session (vehicle_id=%s)', self.vehicle_id)

        for endpoint_attr, operation_name, query, variables_fn in self._STOP_CANDIDATES:
            if self._try_stop_candidate(endpoint_attr, operation_name, query, variables_fn):
                return True

        logger.info('No stop mutation accepted; forcing schedule off as fallback')
        self.set_schedule_off(force=True)
        return False
