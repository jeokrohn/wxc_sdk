from __future__ import annotations

import builtins
from collections.abc import Generator
from datetime import datetime
from json import loads
from os import PathLike
from typing import BinaryIO, Optional, Union, Any

from dateutil.parser import isoparse
from pydantic import Field, TypeAdapter
from requests_toolbelt import MultipartEncoder

from wxc_sdk.api_child import ApiChild
from wxc_sdk.base import ApiModel, _multipart_upload, dt_iso_str, enum_str
from wxc_sdk.base import SafeEnum as Enum


__all__ = ['BargeinResponse', 'Call', 'CallControlsApi', 'CallHistoryRecord', 'CallHistoryRecordTypeEnum',
           'CallPersonalityEnum', 'CallQueueCall', 'CallQueueCallPriority', 'CallStateEnum', 'CallTypeEnum',
           'ExternalVoicemailMwiRequestAction', 'PartyInformation', 'PartyInformationIdType', 'RecallInformation',
           'RecallTypeEnum', 'RecordingStateEnum', 'RedirectionInformation', 'RedirectionReasonEnum',
           'RejectActionEnum']


class RejectActionEnum(str, Enum):
    #: Send the call to busy.
    busy = 'busy'
    #: Send the call to temporarily unavailable.
    temporarily_unavailable = 'temporarilyUnavailable'
    #: Ignore the call by continuing ringback to the caller while no longer alerting the called user's devices.
    ignore = 'ignore'


class CallPersonalityEnum(str, Enum):
    #: An outgoing call originated by the user.
    originator = 'originator'
    #: An incoming call received by the user.
    terminator = 'terminator'
    #: A call that is alerting the user's devices for a Click to Dial action. When the user answers on one of these
    #: alerting devices, the call's personality is updated to originator.
    click_to_dial = 'clickToDial'


class CallStateEnum(str, Enum):
    #: The remote party is being alerted.
    connecting = 'connecting'
    #: The user's devices are alerting for the incoming or Click to Dial call.
    alerting = 'alerting'
    #: The call is connected.
    connected = 'connected'
    #: The user has placed the call on hold.
    held = 'held'
    #: The remote party within the same organization has placed the call on hold.
    remote_held = 'remoteHeld'
    #: The call has been disconnected.
    disconnected = 'disconnected'


class PartyInformationIdType(str, Enum):
    people = 'PEOPLE'
    place = 'PLACE'
    virtual_line = 'VIRTUAL_LINE'


class CallTypeEnum(str, Enum):
    #: The party is within the same location.
    location = 'location'
    #: The party is within the same organization but not within the same location.
    organization = 'organization'
    #: The party is outside the organization.
    external = 'external'
    #: The party is an emergency call destination.
    emergency = 'emergency'
    #: The party is a repair call destination.
    repair = 'repair'
    #: The party does not belong to one of the defined call types. For example, a call to a Call Forwarding Always
    #: feature activation code.
    other = 'other'


class PartyInformation(ApiModel):
    #: The party's name. Only present when the name is available and privacy is not enabled.
    name: Optional[str] = None
    #: The party's number. Only present when the number is available and privacy is not enabled. The number can be
    #: digits or a URI. Some examples for number include: `1234`, `2223334444`, `+12223334444`, `*73`,
    #: `user@company.domain`
    number: Optional[str] = None
    #: The party's person ID. Only present when the person ID is available and privacy is not enabled.
    person_id: Optional[str] = None
    #: The party's place ID. Only present when the place ID is available and privacy is not enabled.
    place_id: Optional[str] = None
    #: The party's virtual line ID. Only present when the virtual line ID is available and privacy is not enabled.
    virtual_line_id: Optional[str] = None
    #: The party's unified identifier - the value of whichever of `personId`, `placeId`, or `virtualLineId` is present.
    #: The resource type of this ID is indicated by `idType`. Only present when an identifier is available and privacy
    #: is not enabled.
    id: Optional[str] = None
    #: The type of identifier in `id`: `PEOPLE` for a person, `PLACE` for a workspace, and `VIRTUAL_LINE` for a virtual
    #: line.
    id_type: Optional[PartyInformationIdType] = None
    #: Indicates whether privacy is enabled for the party's identifying information.
    privacy_enabled: Optional[bool] = None
    #: The call type for the party.
    call_type: Optional[CallTypeEnum] = None


class RedirectionReasonEnum(str, Enum):
    #: The call was redirected on a busy condition. For example, the call was forwarded by Call Forwarding Busy.
    busy = 'busy'
    #: The call was redirected on a no answer condition. For example, the call was forwarded by Call Forwarding No
    #: Answer.
    no_answer = 'noAnswer'
    #: The call was redirected on an unavailable condition. For example, the call was forwarded by Business Continuity.
    unavailable = 'unavailable'
    #: The call was redirected unconditionally. For example, the call was forwarded by Call Forwarding Always.
    unconditional = 'unconditional'
    #: The call was redirected by a service schedule. For example, the call was forwarded by Selective Call Forwarding.
    time_of_day = 'timeOfDay'
    #: The call was redirected by divert action.
    divert = 'divert'
    #: The call was redirected by a follow me service. For example, the call was redirected by Simultaneous Ring.
    follow_me = 'followMe'
    #: The call was redirected by Hunt Group routing.
    hunt_group = 'huntGroup'
    #: The call was redirected by Call Queue routing.
    call_queue = 'callQueue'
    #: The call was redirected on an unknown condition.
    unknown = 'unknown'


class RedirectionInformation(ApiModel):
    #: The reason the incoming call was redirected.
    reason: Optional[RedirectionReasonEnum] = None
    #: The details of a party who redirected the incoming call.
    redirecting_party: Optional[PartyInformation] = None


class RecallTypeEnum(str, Enum):
    #: The user is being recalled for a call park they initiated.
    park = 'park'


class RecallInformation(ApiModel):
    #: The type of recall the incoming call is for. Park is the only type of recall currently supported but additional
    #: values may be added in the future.
    type: Optional[RecallTypeEnum] = None
    #: If the type is park, contains the details of where the call was parked. For example, if user A parks a call
    #: against user B and A is recalled for the park, then this field contains B's information in A's incoming call
    #: details. Only present when the type is park.
    party: Optional[PartyInformation] = None


class RecordingStateEnum(str, Enum):
    #: Recording has been requested for the call but has not yet started.
    pending = 'pending'
    #: Recording is active for the call.
    started = 'started'
    #: Recording has been paused for the call.
    paused = 'paused'
    #: Recording has been stopped for the call.
    stopped = 'stopped'
    #: Recording failed for the call.
    failed = 'failed'


class Call(ApiModel):
    #: The call identifier of the call.
    id: Optional[str] = None
    #: The call session identifier of the call session the call belongs to. This can be used to correlate multiple
    #: calls that are part of the same call session.
    call_session_id: Optional[str] = None
    #: The personality of the call.
    personality: Optional[CallPersonalityEnum] = None
    #: The current state of the call.
    state: Optional[CallStateEnum] = None
    #: The remote party's details. For example, if user A calls user B then B is the remote party in A's outgoing call
    #: details and A is the remote party in B's incoming call details.
    remote_party: Optional[PartyInformation] = None
    #: The appearance value for the call. The appearance value can be used to display the user's calls in an order
    #: consistent with the user's devices. Only present when the call has an appearance value assigned.
    appearance: Optional[int] = None
    #: The date and time the call was created.
    created: Optional[datetime] = None
    #: The date and time the call was answered. Only present when the call has been answered.
    answered: Optional[datetime] = None
    #: The list of details for previous redirections of the incoming call ordered from most recent to least recent. For
    #: example, if user B forwards an incoming call to user C, then a redirection entry is present for B's forwarding
    #: in C's incoming call details. Only present when there were previous redirections and the incoming call's state
    #: is alerting.
    redirections: Optional[list[RedirectionInformation]] = None
    #: The recall details for the incoming call. Only present when the incoming call is for a recall.
    recall: Optional[RecallInformation] = None
    #: The call's current recording state. Only present when the user's call recording has been invoked during the life
    #: of the call.
    recording_state: Optional[RecordingStateEnum] = None
    #: Indicates whether the call is capable of using the `mute
    #: <https://developer.webex.com/docs/api/v1/call-controls/mute>`_ and `unmute
    mute_capable: Optional[bool] = None
    #: Indicates whether the call is currently muted.
    muted: Optional[bool] = None


class CallHistoryRecordTypeEnum(str, Enum):
    #: A call history record for an outgoing call placed by the user.
    placed = 'placed'
    #: A call history record for an incoming call to the user that was not answered.
    missed = 'missed'
    #: A call history record for an incoming call to the user that was answered.
    received = 'received'


class CallHistoryRecord(ApiModel):
    #: The type of call history record.
    type: Optional[CallHistoryRecordTypeEnum] = None
    #: The name of the called/calling party. Only present when the name is available and privacy is not enabled.
    name: Optional[str] = None
    #: The number of the called/calling party. Only present when the number is available and privacy is not enabled.
    #: The number can be digits or a URI. Some examples for number include: `1234`, `2223334444`, `+12223334444`,
    #: `*73`, `user@company.domain`
    number: Optional[str] = None
    #: Indicates whether privacy is enabled for the name and number.
    privacy_enabled: Optional[bool] = None
    #: The date and time the call history record was created. For a placed call history record, this is when the call
    #: was placed. For a missed call history record, this is when the call was disconnected. For a received call
    #: history record, this is when the call was answered.
    time: Optional[datetime] = None


class ExternalVoicemailMwiRequestAction(str, Enum):
    set = 'SET'
    clear = 'CLEAR'


class CallQueueCallPriority(str, Enum):
    highest = 'highest'
    high = 'high'
    medium = 'medium'
    low = 'low'


class CallQueueCall(ApiModel):
    #: The call identifier of the call currently in the queue.
    call_id: Optional[str] = None
    #: The call identifier of the original call that entered the queue. This differs from `callId` when the call
    #: currently in the queue is a new call leg derived from the original call - for example, a Call Queue callback,
    #: where `callId` is the new callback call and `origCallId` is the original call that entered the queue. Only
    #: present when it differs from the call's `callId`.
    orig_call_id: Optional[str] = None
    #: A unique identifier for the call session the call belongs to. This can be used to correlate multiple calls that
    #: are part of the same call session.
    call_session_id: Optional[str] = None
    #: The remote party's details for the call waiting in the queue.
    remote_party: Optional[PartyInformation] = None
    #: The date and time the call was added to the queue.
    add_time: Optional[datetime] = None
    #: The date and time the call was removed from the queue. Only present when the call has been removed from the
    #: queue.
    remove_time: Optional[datetime] = None
    #: Indicates whether the call entered the queue as a mandatory entrance.
    mandatory_entrance: Optional[bool] = None
    #: Indicates whether the call has been bounced from an agent back to the queue.
    bounced: Optional[bool] = None
    #: Indicates whether the call has been reordered within the queue.
    reordered: Optional[bool] = None
    #: The wait time, in milliseconds, preserved for the call when it was moved between queues.
    preserved_wait_time: Optional[int] = None
    #: The phone number of the Call Queue the call is waiting in.
    queue_number: Optional[str] = None
    #: The name of the Call Queue the call is waiting in.
    queue_name: Optional[str] = None
    #: The priority of the call within the queue. Only present for premium Call Queues that assign a priority.
    priority: Optional[CallQueueCallPriority] = None
    #: The identifier of the agent (person, workspace, or virtual line) who is answering, or has answered, the call.
    #: The resource type of this identifier is indicated by `answeringAgentType`. Only present when the call is being
    #: answered.
    answering_agent_id: Optional[str] = None
    #: The type of agent identified by `answeringAgentId`: `PEOPLE` for a user, `PLACE` for a workspace, and
    #: `VIRTUAL_LINE` for a virtual line. Only present when the call is being answered.
    answering_agent_type: Optional[PartyInformationIdType] = None
    #: The call identifier of the answering agent's terminating call. Use this value to correlate the queue call with
    #: other call events associated with the agent. Only present when the call is being answered.
    answering_call_id: Optional[str] = None
    #: The SIP Call-ID of the answering call. Only present when the call is being answered.
    answering_network_call_id: Optional[str] = None


class BargeinResponse(ApiModel):
    #: A unique identifier for the call which is used in all subsequent commands for this call.
    call_id: Optional[str] = None
    #: A unique identifier for the call session the call belongs to. This can be used to correlate multiple calls that
    #: are part of the same call session.
    call_session_id: Optional[str] = None


class CallControlsApi(ApiChild, base='telephony'):
    """
    Call Controls
    
    Call Control APIs in support of Webex Calling. All `GET` commands require the `spark:calls_read` scope while all
    other commands require the `spark:calls_write` scope.
    
    **Notes:**
    
    - These APIs support 3rd Party Call Control only.
    
    - The Call Control APIs are only for use by Webex Calling Multi Tenant users and not applicable for users hosted on
    UCM, including Dedicated Instance users.
    
    - The Call Control APIs are not supported by Service Apps. Please see Call Control Members APIs for Service Apps
    support.
    """

    def listcalls(self, line_owner_id: str = None) -> builtins.list[Call]:
        """
        List Calls

        Get the list of details for all active calls associated with the user.

        :param line_owner_id: The ID of a user, workspace, or virtual line for which there is a secondary line on a
            device owned by the user invoking the API.
        :type line_owner_id: str
        :rtype: list[Call]
        """
        params: dict[str, Any] = dict()
        if line_owner_id is not None:
            params['lineOwnerId'] = line_owner_id
        url = self.ep('calls')
        data = super().get(url, params=params)
        r = TypeAdapter(list[Call]).validate_python(data['items'])
        return r

    def answer(self, call_id: str, endpoint_id: str = None, line_owner_id: str = None) -> None:
        """
        Answer

        Answer an incoming call. When no endpointId is specified, the call is answered on the user's primary device.
        When an endpointId is specified, the call is answered on the device or application identified by the
        endpointId. The answer API is rejected if the device is not alerting for the call or the device does not
        support answer via API.

        :param call_id: The call identifier of the call to be answered.
        :type call_id: str
        :param endpoint_id: The ID of the device or application to answer the call on. The `endpointId` must be one of
            the endpointIds returned by the `Get Preferred Answer Endpoint API
            <https://developer.webex.com/docs/api/v1/user-call-settings-2-2/get-preferred-answer-endpoint>`_.
        :type endpoint_id: str
        :param line_owner_id: The ID of a user, workspace, or virtual line for which there is a secondary line on a
            device owned by the user invoking the API.
        :type line_owner_id: str
        :rtype: None
        """
        body: dict[str, Any] = dict()
        body['callId'] = call_id
        if endpoint_id is not None:
            body['endpointId'] = endpoint_id
        if line_owner_id is not None:
            body['lineOwnerId'] = line_owner_id
        url = self.ep('calls/answer')
        super().post(url, json=body)

    def bargein(self, target: str, endpoint_id: str = None, single_number_reach_phone_number: str = None,
                line_owner_id: str = None) -> BargeinResponse:
        """
        Barge In

        Barge-in on another user's answered call. A new call is initiated to perform the barge-in in a similar manner
        to the dial command.

        :param target: Identifies the user to barge-in on. The target can be digits or a URI. Some examples for target
            include: `1234`, `2223334444`, `+12223334444`, `tel:+12223334444`, `user@company.domain`,
            `sip:user@company.domain`
        :type target: str
        :param endpoint_id: The ID of the device or application to use for the barge-in. The `endpointId` must be one
            of the endpointIds returned by the `Get Preferred Answer Endpoint API
            <https://developer.webex.com/docs/api/v1/user-call-settings-2-2/get-preferred-answer-endpoint>`_. Mutually exclusive with
            `singleNumberReachPhoneNumber`.
        :type endpoint_id: str
        :param single_number_reach_phone_number: The Single Number Reach phone number to use for the barge-in. Mutually
            exclusive with `endpointId`.
        :type single_number_reach_phone_number: str
        :param line_owner_id: The ID of a user, workspace, or virtual line for which there is a secondary line on a
            device owned by the user invoking the API.
        :type line_owner_id: str
        :rtype: :class:`BargeinResponse`
        """
        body: dict[str, Any] = dict()
        body['target'] = target
        if endpoint_id is not None:
            body['endpointId'] = endpoint_id
        if single_number_reach_phone_number is not None:
            body['singleNumberReachPhoneNumber'] = single_number_reach_phone_number
        if line_owner_id is not None:
            body['lineOwnerId'] = line_owner_id
        url = self.ep('calls/bargeIn')
        data = super().post(url, json=body)
        r = BargeinResponse.model_validate(data)
        return r

    def dial(self, destination: str, endpoint_id: str = None, single_number_reach_phone_number: str = None,
             line_owner_id: str = None) -> BargeinResponse:
        """
        Dial

        Initiate an outbound call to a specified destination. This is also commonly referred to as Click to Call or
        Click to Dial. Alerts occur on all the devices belonging to a user unless an optional endpointId is specified
        in which case only the device or application identified by the endpointId is alerted. When a user answers an
        alerting device, an outbound call is placed from that device to the destination.

        :param destination: The destination to be dialed. The destination can be digits or a URI. Some examples for
            destination include: `1234`, `2223334444`, `+12223334444`, `*73`, `tel:+12223334444`,
            `user@company.domain`, and `sip:user@company.domain`.
        :type destination: str
        :param endpoint_id: The ID of the device or application to use for the call. The `endpointId` must be one of
            the endpointIds returned by the `Get Preferred Answer Endpoint API
            <https://developer.webex.com/docs/api/v1/user-call-settings-2-2/get-preferred-answer-endpoint>`_. Mutually exclusive with
            `singleNumberReachPhoneNumber`.
        :type endpoint_id: str
        :param single_number_reach_phone_number: The Single Number Reach phone number to use for the call. Mutually
            exclusive with `endpointId`.
        :type single_number_reach_phone_number: str
        :param line_owner_id: The ID of a user, workspace, or virtual line for which there is a secondary line on a
            device owned by the user invoking the API.
        :type line_owner_id: str
        :rtype: :class:`BargeinResponse`
        """
        body: dict[str, Any] = dict()
        body['destination'] = destination
        if endpoint_id is not None:
            body['endpointId'] = endpoint_id
        if single_number_reach_phone_number is not None:
            body['singleNumberReachPhoneNumber'] = single_number_reach_phone_number
        if line_owner_id is not None:
            body['lineOwnerId'] = line_owner_id
        url = self.ep('calls/dial')
        data = super().post(url, json=body)
        r = BargeinResponse.model_validate(data)
        return r

    def divert(self, call_id: str, destination: str = None, to_voicemail: bool = None,
               line_owner_id: str = None) -> None:
        """
        Divert

        Divert a call to a destination or a user's voicemail. This is also commonly referred to as a Blind Transfer.

        :param call_id: The call identifier of the call to divert.
        :type call_id: str
        :param destination: The destination to divert the call to. If toVoicemail is false, destination is required.
            The destination can be digits or a URI. Some examples for destination include: `1234`, `2223334444`,
            `+12223334444`, `*73`, `tel:+12223334444`, `user@company.domain`, `sip:user@company.domain`
        :type destination: str
        :param to_voicemail: If set to true, the call is diverted to voicemail. If no destination is specified, the
            call is diverted to the user's own voicemail. If a destination is specified, the call is diverted to the
            specified user's voicemail.
        :type to_voicemail: bool
        :param line_owner_id: The ID of a user, workspace, or virtual line for which there is a secondary line on a
            device owned by the user invoking the API.
        :type line_owner_id: str
        :rtype: None
        """
        body: dict[str, Any] = dict()
        body['callId'] = call_id
        if destination is not None:
            body['destination'] = destination
        if to_voicemail is not None:
            body['toVoicemail'] = to_voicemail
        if line_owner_id is not None:
            body['lineOwnerId'] = line_owner_id
        url = self.ep('calls/divert')
        super().post(url, json=body)

    def hangup(self, call_id: str, line_owner_id: str = None) -> None:
        """
        Hangup

        Hangup a call. If used on an unanswered incoming call, the call is rejected and sent to busy.

        :param call_id: The call identifier of the call to hangup.
        :type call_id: str
        :param line_owner_id: The ID of a user, workspace, or virtual line for which there is a secondary line on a
            device owned by the user invoking the API.
        :type line_owner_id: str
        :rtype: None
        """
        body: dict[str, Any] = dict()
        body['callId'] = call_id
        if line_owner_id is not None:
            body['lineOwnerId'] = line_owner_id
        url = self.ep('calls/hangup')
        super().post(url, json=body)

    def listcallhistory(self, type: CallHistoryRecordTypeEnum = None) -> builtins.list[CallHistoryRecord]:
        """
        List Call History

        Get the list of call history records for the user. A maximum of 20 call history records per type (`placed`,
        `missed`, `received`) are returned.

        :param type: The type of call history records to retrieve. If not specified, then all call history records are
            retrieved.
        :type type: CallHistoryRecordTypeEnum
        :rtype: list[CallHistoryRecord]
        """
        params: dict[str, Any] = dict()
        if type is not None:
            params['type'] = enum_str(type)
        url = self.ep('calls/history')
        data = super().get(url, params=params)
        r = TypeAdapter(list[CallHistoryRecord]).validate_python(data['items'])
        return r

    def hold(self, call_id: str, line_owner_id: str = None) -> None:
        """
        Hold

        Hold a connected call.

        :param call_id: The call identifier of the call to hold.
        :type call_id: str
        :param line_owner_id: The ID of a user, workspace, or virtual line for which there is a secondary line on a
            device owned by the user invoking the API.
        :type line_owner_id: str
        :rtype: None
        """
        body: dict[str, Any] = dict()
        body['callId'] = call_id
        if line_owner_id is not None:
            body['lineOwnerId'] = line_owner_id
        url = self.ep('calls/hold')
        super().post(url, json=body)

    def mute(self, call_id: str, line_owner_id: str = None) -> None:
        """
        Mute

        Mute a call. This API can only be used for a call that reports itself as mute capable via the muteCapable field
        in the call details.

        :param call_id: The call identifier of the call to mute.
        :type call_id: str
        :param line_owner_id: The ID of a user, workspace, or virtual line for which there is a secondary line on a
            device owned by the user invoking the API.
        :type line_owner_id: str
        :rtype: None
        """
        body: dict[str, Any] = dict()
        body['callId'] = call_id
        if line_owner_id is not None:
            body['lineOwnerId'] = line_owner_id
        url = self.ep('calls/mute')
        super().post(url, json=body)

    def park(self, call_id: str, destination: str = None, is_group_park: bool = None,
             line_owner_id: str = None) -> PartyInformation:
        """
        Park

        Park a connected call. The number field in the response can be used as the destination for the retrieve command
        to retrieve the parked call.

        :param call_id: The call identifier of the call to park.
        :type call_id: str
        :param destination: Identifes where the call is to be parked. If not provided, the call is parked against the
            parking user. The destination can be digits or a URI. Some examples for destination include: `1234`,
            `2223334444`, `+12223334444`, `*73`, `tel:+12223334444`, `user@company.domain`, `sip:user@company.domain`
        :type destination: str
        :param is_group_park: If set to`true`, the call is parked against an automatically selected member of the
            user's call park group and the destination parameter is ignored.
        :type is_group_park: bool
        :param line_owner_id: The ID of a user, workspace, or virtual line for which there is a secondary line on a
            device owned by the user invoking the API.
        :type line_owner_id: str
        :rtype: PartyInformation
        """
        body: dict[str, Any] = dict()
        body['callId'] = call_id
        if destination is not None:
            body['destination'] = destination
        if is_group_park is not None:
            body['isGroupPark'] = is_group_park
        if line_owner_id is not None:
            body['lineOwnerId'] = line_owner_id
        url = self.ep('calls/park')
        data = super().post(url, json=body)
        r = PartyInformation.model_validate(data['parkedAgainst'])
        return r

    def pauserecording(self, call_id: str = None, line_owner_id: str = None) -> None:
        """
        Pause Recording

        Pause recording on a call. Use of this API is only valid when a call is being recorded and the user's call
        recording mode is set to "On Demand" or "Always with Pause/Resume".

        :param call_id: The call identifier of the call to pause recording.
        :type call_id: str
        :param line_owner_id: The ID of a user, workspace, or virtual line for which there is a secondary line on a
            device owned by the user invoking the API.
        :type line_owner_id: str
        :rtype: None
        """
        body: dict[str, Any] = dict()
        if call_id is not None:
            body['callId'] = call_id
        if line_owner_id is not None:
            body['lineOwnerId'] = line_owner_id
        url = self.ep('calls/pauseRecording')
        super().post(url, json=body)

    def pickup(self, target: str = None, endpoint_id: str = None, single_number_reach_phone_number: str = None,
               line_owner_id: str = None) -> BargeinResponse:
        """
        Pickup

        Picks up an incoming call to another user. A new call is initiated to perform the pickup in a similar manner to
        the dial command. When target is not present, the API pickups up a call from the user's call pickup group.
        When target is present, the API pickups an incoming call from the specified target user.

        :param target: Identifies the user to pickup an incoming call from. If not provided, an incoming call to the
            user's call pickup group is picked up. The target can be digits or a URI. Some examples for target
            include: `1234`, `2223334444`, `+12223334444`, `tel:+12223334444`, `user@company.domain`,
            `sip:user@company.domain`
        :type target: str
        :param endpoint_id: The ID of the device or application to use for the pickup. The `endpointId` must be one of
            the endpointIds returned by the `Get Preferred Answer Endpoint API
            <https://developer.webex.com/docs/api/v1/user-call-settings-2-2/get-preferred-answer-endpoint>`_. Mutually exclusive with
            `singleNumberReachPhoneNumber`.
        :type endpoint_id: str
        :param single_number_reach_phone_number: The Single Number Reach phone number to use for the pickup. Mutually
            exclusive with `endpointId`.
        :type single_number_reach_phone_number: str
        :param line_owner_id: The ID of a user, workspace, or virtual line for which there is a secondary line on a
            device owned by the user invoking the API.
        :type line_owner_id: str
        :rtype: :class:`BargeinResponse`
        """
        body: dict[str, Any] = dict()
        if target is not None:
            body['target'] = target
        if endpoint_id is not None:
            body['endpointId'] = endpoint_id
        if single_number_reach_phone_number is not None:
            body['singleNumberReachPhoneNumber'] = single_number_reach_phone_number
        if line_owner_id is not None:
            body['lineOwnerId'] = line_owner_id
        url = self.ep('calls/pickup')
        data = super().post(url, json=body)
        r = BargeinResponse.model_validate(data)
        return r

    def pull(self, endpoint_id: str = None, line_owner_id: str = None) -> BargeinResponse:
        """
        Pull

        Pull a call from one device to another. A temporary new call is initiated to perform the call pull in a similar
        manner to the dial command. When a user answers an alerting device, the device is connected to the pulled call
        and the new call created for the call pull is released.

        :param endpoint_id: The ID of the device or application to use for the retrieval. The `endpointId` must be one
            of the endpointIds returned by the `Get Preferred Answer Endpoint API
            <https://developer.webex.com/docs/api/v1/user-call-settings-2-2/get-preferred-answer-endpoint>`_.
        :type endpoint_id: str
        :param line_owner_id: The ID of a user, workspace, or virtual line for which there is a secondary line on a
            device owned by the user invoking the API.
        :type line_owner_id: str
        :rtype: :class:`BargeinResponse`
        """
        body: dict[str, Any] = dict()
        if endpoint_id is not None:
            body['endpointId'] = endpoint_id
        if line_owner_id is not None:
            body['lineOwnerId'] = line_owner_id
        url = self.ep('calls/pull')
        data = super().post(url, json=body)
        r = BargeinResponse.model_validate(data)
        return r

    def push(self, call_id: str = None, line_owner_id: str = None) -> None:
        """
        Push

        Pushes a call from the assistant to the executive the call is associated with. Use of this API is only valid
        when the assistant's call is associated with an executive.

        :param call_id: The call identifier of the call to push.
        :type call_id: str
        :param line_owner_id: The ID of a user, workspace, or virtual line for which there is a secondary line on a
            device owned by the user invoking the API.
        :type line_owner_id: str
        :rtype: None
        """
        body: dict[str, Any] = dict()
        if call_id is not None:
            body['callId'] = call_id
        if line_owner_id is not None:
            body['lineOwnerId'] = line_owner_id
        url = self.ep('calls/push')
        super().post(url, json=body)

    def reject(self, call_id: str, action: RejectActionEnum = None, line_owner_id: str = None) -> None:
        """
        Reject

        Reject an unanswered incoming call.

        :param call_id: The call identifier of the call to be rejected.
        :type call_id: str
        :param action: The rejection action to apply to the call. The busy action is applied if no specific action is
            provided.
        :type action: RejectActionEnum
        :param line_owner_id: The ID of a user, workspace, or virtual line for which there is a secondary line on a
            device owned by the user invoking the API.
        :type line_owner_id: str
        :rtype: None
        """
        body: dict[str, Any] = dict()
        body['callId'] = call_id
        if action is not None:
            body['action'] = enum_str(action)
        if line_owner_id is not None:
            body['lineOwnerId'] = line_owner_id
        url = self.ep('calls/reject')
        super().post(url, json=body)

    def resume(self, call_id: str, line_owner_id: str = None) -> None:
        """
        Resume

        Resume a held call.

        :param call_id: The call identifier of the call to resume.
        :type call_id: str
        :param line_owner_id: The ID of a user, workspace, or virtual line for which there is a secondary line on a
            device owned by the user invoking the API.
        :type line_owner_id: str
        :rtype: None
        """
        body: dict[str, Any] = dict()
        body['callId'] = call_id
        if line_owner_id is not None:
            body['lineOwnerId'] = line_owner_id
        url = self.ep('calls/resume')
        super().post(url, json=body)

    def resumerecording(self, call_id: str = None, line_owner_id: str = None) -> None:
        """
        Resume Recording

        Resume recording a call. Use of this API is only valid when a call's recording is paused and the user's call
        recording mode is set to "On Demand" or "Always with Pause/Resume".

        :param call_id: The call identifier of the call to resume recording.
        :type call_id: str
        :param line_owner_id: The ID of a user, workspace, or virtual line for which there is a secondary line on a
            device owned by the user invoking the API.
        :type line_owner_id: str
        :rtype: None
        """
        body: dict[str, Any] = dict()
        if call_id is not None:
            body['callId'] = call_id
        if line_owner_id is not None:
            body['lineOwnerId'] = line_owner_id
        url = self.ep('calls/resumeRecording')
        super().post(url, json=body)

    def retrieve(self, destination: str = None, endpoint_id: str = None, single_number_reach_phone_number: str = None,
                 line_owner_id: str = None) -> BargeinResponse:
        """
        Retrieve

        Retrieve a parked call. A new call is initiated to perform the retrieval in a similar manner to the dial
        command. The number field from the park command response can be used as the destination for the retrieve
        command.

        :param destination: Identifies where the call is parked. The number field from the park command response can be
            used as the destination for the retrieve command. If not provided, the call parked against the retrieving
            user is retrieved. The destination can be digits or a URI. Some examples for destination include: `1234`,
            `2223334444`, `+12223334444`, `*73`, `tel:+12223334444`, `user@company.domain`, `sip:user@company.domain`
        :type destination: str
        :param endpoint_id: The ID of the device or application to use for the retrieval. The `endpointId` must be one
            of the endpointIds returned by the `Get Preferred Answer Endpoint API
            <https://developer.webex.com/docs/api/v1/user-call-settings-2-2/get-preferred-answer-endpoint>`_. Mutually exclusive with
            `singleNumberReachPhoneNumber`.
        :type endpoint_id: str
        :param single_number_reach_phone_number: The Single Number Reach phone number to use for the retrieval.
            Mutually exclusive with `endpointId`.
        :type single_number_reach_phone_number: str
        :param line_owner_id: The ID of a user, workspace, or virtual line for which there is a secondary line on a
            device owned by the user invoking the API.
        :type line_owner_id: str
        :rtype: :class:`BargeinResponse`
        """
        body: dict[str, Any] = dict()
        if destination is not None:
            body['destination'] = destination
        if endpoint_id is not None:
            body['endpointId'] = endpoint_id
        if single_number_reach_phone_number is not None:
            body['singleNumberReachPhoneNumber'] = single_number_reach_phone_number
        if line_owner_id is not None:
            body['lineOwnerId'] = line_owner_id
        url = self.ep('calls/retrieve')
        data = super().post(url, json=body)
        r = BargeinResponse.model_validate(data)
        return r

    def startrecording(self, call_id: str = None, line_owner_id: str = None) -> None:
        """
        Start Recording

        Start recording a call. Use of this API is only valid when the user's call recording mode is set to "On
        Demand".

        :param call_id: The call identifier of the call to start recording.
        :type call_id: str
        :param line_owner_id: The ID of a user, workspace, or virtual line for which there is a secondary line on a
            device owned by the user invoking the API.
        :type line_owner_id: str
        :rtype: None
        """
        body: dict[str, Any] = dict()
        if call_id is not None:
            body['callId'] = call_id
        if line_owner_id is not None:
            body['lineOwnerId'] = line_owner_id
        url = self.ep('calls/startRecording')
        super().post(url, json=body)

    def stoprecording(self, call_id: str = None, line_owner_id: str = None) -> None:
        """
        Stop Recording

        Stop recording a call. Use of this API is only valid when a call is being recorded and the user's call
        recording mode is set to "On Demand".

        :param call_id: The call identifier of the call to stop recording.
        :type call_id: str
        :param line_owner_id: The ID of a user, workspace, or virtual line for which there is a secondary line on a
            device owned by the user invoking the API.
        :type line_owner_id: str
        :rtype: None
        """
        body: dict[str, Any] = dict()
        if call_id is not None:
            body['callId'] = call_id
        if line_owner_id is not None:
            body['lineOwnerId'] = line_owner_id
        url = self.ep('calls/stopRecording')
        super().post(url, json=body)

    def transfer(self, call_id1: str = None, call_id2: str = None, destination: str = None,
                 line_owner_id: str = None) -> BargeinResponse:
        """
        Transfer

        Transfer two calls together.

        Unanswered incoming calls cannot be transferred but can be diverted using the divert API.

        If the user has only two calls and wants to transfer them together, the `callId1` and `callId2` parameters are
        optional and when not provided the calls are automatically selected and transferred.

        If the user has more than two calls and wants to transfer two of them together, the `callId1` and `callId2`
        parameters are mandatory to specify which calls are being transferred. Those are also commonly referred to as
        Attended Transfer, Consultative Transfer, or Supervised Transfer and will return a `204` response.

        If the user wants to transfer one call to a new destination but only when the destination responds, the
        `callId1` and destination parameters are mandatory to specify the call being transferred and the destination.

        This is referred to as a Mute Transfer and is similar to the divert API with the difference of waiting for the
        destination to respond prior to transferring the call. If the destination does not respond, the call is not
        transferred. This will return a `201` response.

        :param call_id1: The call identifier of the first call to transfer. This parameter is mandatory if either
            `callId2` or `destination` is provided.
        :type call_id1: str
        :param call_id2: The call identifier of the second call to transfer. This parameter is mandatory if `callId1`
            is provided and `destination` is not provided.
        :type call_id2: str
        :param destination: The destination to be transferred to. The destination can be digits or a URI. Some examples
            for destination include: `1234`, `2223334444`, `+12223334444`, `tel:+12223334444`, `user@company.domain`,
            `sip:user@company.domain`. This parameter is mandatory if `callId1` is provided and `callId2` is not
            provided.
        :type destination: str
        :param line_owner_id: The ID of a user, workspace, or virtual line for which there is a secondary line on a
            device owned by the user invoking the API.
        :type line_owner_id: str
        :rtype: :class:`BargeinResponse`
        """
        body: dict[str, Any] = dict()
        if call_id1 is not None:
            body['callId1'] = call_id1
        if call_id2 is not None:
            body['callId2'] = call_id2
        if destination is not None:
            body['destination'] = destination
        if line_owner_id is not None:
            body['lineOwnerId'] = line_owner_id
        url = self.ep('calls/transfer')
        data = super().post(url, json=body)
        r = BargeinResponse.model_validate(data)
        return r

    def transmitdtmf(self, call_id: str = None, dtmf: str = None, line_owner_id: str = None) -> None:
        """
        Transmit DTMF

        Transmit DTMF digits to a call.

        :param call_id: The call identifier of the call to transmit DTMF digits for.
        :type call_id: str
        :param dtmf: The DTMF digits to transmit. Each digit must be part of the following set: `[0, 1, 2, 3, 4, 5, 6,
            7, 8, 9, *, #, A, B, C, D]`. A comma "," may be included to indicate a pause between digits. For the value
            '1,234' the DTMF 1 digit is initially sent. After a pause, the DTMF 2, 3, and 4 digits are sent
            successively.
        :type dtmf: str
        :param line_owner_id: The ID of a user, workspace, or virtual line for which there is a secondary line on a
            device owned by the user invoking the API.
        :type line_owner_id: str
        :rtype: None
        """
        body: dict[str, Any] = dict()
        if call_id is not None:
            body['callId'] = call_id
        if dtmf is not None:
            body['dtmf'] = dtmf
        if line_owner_id is not None:
            body['lineOwnerId'] = line_owner_id
        url = self.ep('calls/transmitDtmf')
        super().post(url, json=body)

    def unmute(self, call_id: str, line_owner_id: str = None) -> None:
        """
        Unmute

        Unmute a call. This API can only be used for a call that reports itself as mute capable via the muteCapable
        field in the call details.

        :param call_id: The call identifier of the call to unmute.
        :type call_id: str
        :param line_owner_id: The ID of a user, workspace, or virtual line for which there is a secondary line on a
            device owned by the user invoking the API.
        :type line_owner_id: str
        :rtype: None
        """
        body: dict[str, Any] = dict()
        body['callId'] = call_id
        if line_owner_id is not None:
            body['lineOwnerId'] = line_owner_id
        url = self.ep('calls/unmute')
        super().post(url, json=body)

    def getcalldetails(self, call_id: str, line_owner_id: str = None) -> Call:
        """
        Get Call Details

        Get the details of the specified active call for the user.

        :param call_id: The call identifier of the call.
        :type call_id: str
        :param line_owner_id: The ID of a user, workspace, or virtual line for which there is a secondary line on a
            device owned by the user invoking the API.
        :type line_owner_id: str
        :rtype: :class:`Call`
        """
        params: dict[str, Any] = dict()
        if line_owner_id is not None:
            params['lineOwnerId'] = line_owner_id
        url = self.ep(f'calls/{call_id}')
        data = super().get(url, params=params)
        r = Call.model_validate(data)
        return r

    def post_external_voicemail_mwi(self, id: str, action: ExternalVoicemailMwiRequestAction,
                                    org_id: str = None) -> None:
        """
        Set or Clear Message Waiting Indicator (MWI) Status

        Enables an external voicemail service to SET or CLEAR the Message Waiting Indicator (MWI) for a person or
        workspace.

        Invoke the API using a bearer token from a Service App in the target organization, created by a full admin with
        the scope `spark-admin:calls_write`.

        Specify the target user or workspace with the required `id` query parameter.

        Optionally, use the orgId parameter to indicate the organization; if omitted, the Service App’s organization is
        used.

        If `orgId` is provided, it must match the Service App’s organization or be a managed organization.

        Set the desired action (SET or CLEAR) in the message body’s action field.

        Learn more about `using Webex Service Apps
        <https://developer.webex.com/messaging/docs/service-apps>`_.

        :param id: Unique identifier for the user or workspace.
        :type id: str
        :param action: Indicates whether to SET or CLEAR the MWI status.
        :type action: ExternalVoicemailMwiRequestAction
        :param org_id: Id of the organization to which the user or workspace belongs. If not provided, the orgId of the
            Service App is used. If provided, the organization must be the same as or managed by the Service App's
            organization.
        :type org_id: str
        :rtype: None
        """
        params: dict[str, Any] = dict()
        params['id'] = id
        if org_id is not None:
            params['orgId'] = org_id
        body: dict[str, Any] = dict()
        body['action'] = enum_str(action)
        url = self.ep('externalVoicemail/mwi')
        super().post(url, params=params, json=body)

    def listcallqueuecalls(self, queue_id: str) -> builtins.list[CallQueueCall]:
        """
        List Call Queue Calls

        List the calls currently in the specified Call Queue. The returned calls follow the same format as the Call
        Queue events emitted by Webex Calling and include the caller details, position information (priority), and
        queue timing for each call currently waiting in the queue.

        :param queue_id: The unique identifier of the Call Queue whose calls are to be listed.
        :type queue_id: str
        :rtype: list[CallQueueCall]
        """
        url = self.ep(f'queues/{queue_id}/calls')
        data = super().get(url)
        r = TypeAdapter(list[CallQueueCall]).validate_python(data['items'])
        return r
