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


__all__ = ['Status', 'Webhook', 'WebhookEvent', 'WebhookResource', 'WebhookStatus', 'WebhooksApi']


class WebhookResource(str, Enum):
    #: `Attachment Actions
    #: <https://developer.webex.com/docs/api/v1/attachment-actions>`_ resource.
    attachment_actions = 'attachmentActions'
    #: `data sources
    #: <https://developer.webex.com/docs/api/v1/data-sources>`_ resource.
    data_sources = 'dataSources'
    #: `Memberships
    #: <https://developer.webex.com/docs/api/v1/memberships>`_ resource.
    memberships = 'memberships'
    #: `Messages
    #: <https://developer.webex.com/docs/api/v1/messages>`_ resource.
    messages = 'messages'
    #: `Rooms
    #: <https://developer.webex.com/docs/api/v1/rooms>`_ resource.
    rooms = 'rooms'
    #: `Meetings
    #: <https://developer.webex.com/docs/api/v1/meetings>`_ resource.
    meetings = 'meetings'
    #: `Recordings
    #: <https://developer.webex.com/docs/api/v1/recordings>`_ resource.
    recordings = 'recordings'
    #: `CallRecordings
    #: <https://developer.webex.com/docs/api/v1/converged-recordings>`_ resource.
    converged_recordings = 'convergedRecordings'
    #: `Meeting Participants
    #: <https://developer.webex.com/docs/api/v1/meeting-participants>`_ resource.
    meeting_participants = 'meetingParticipants'
    #: `Meeting Transcripts
    #: <https://developer.webex.com/docs/api/v1/meeting-transcripts>`_ resource.
    meeting_transcripts = 'meetingTranscripts'
    #: `Webex Calling
    #: <https://developer.webex.com/docs/webex-calling-overview>`_ call resources.
    telephony_calls = 'telephony_calls'
    #: `Webex Calling
    #: <https://developer.webex.com/docs/webex-calling-overview>`_ conference controls resource.
    telephony_conference = 'telephony_conference'
    #: `Webex Calling
    #: <https://developer.webex.com/docs/webex-calling-overview>`_ voicemail message waiting indicator resource.
    telephony_mwi = 'telephony_mwi'
    #: Performance counter for a dedicated instance.
    uc_counters = 'uc_counters'
    #: Service App authorization notification.
    service_app = 'serviceApp'
    #: Admin Batch Jobs notification.
    admin_batch_jobs = 'adminBatchJobs'


class WebhookEvent(str, Enum):
    #: An object was created.
    created = 'created'
    #: An object was updated.
    updated = 'updated'
    #: An object was deleted.
    deleted = 'deleted'
    #: A meeting was started.
    started = 'started'
    #: A meeting was ended.
    ended = 'ended'
    #: A participant joined.
    joined = 'joined'
    #: A participant left.
    left = 'left'
    #: A room was migrated to a different geography. The roomId has changed.
    migrated = 'migrated'
    #: A Service App was authorized.
    authorized = 'authorized'
    #: A Service App was deauthorized.
    deauthorized = 'deauthorized'
    #: Status of admin batch job was changed.
    status_changed = 'statusChanged'


class WebhookStatus(str, Enum):
    #: Webhook is active.
    active = 'active'
    #: Webhook is inactive.
    inactive = 'inactive'


class Webhook(ApiModel):
    #: A unique identifier for the webhook.
    id: Optional[str] = None
    #: A user-friendly name for the webhook.
    name: Optional[str] = None
    #: URL that receives POST requests for each event.
    target_url: Optional[str] = None
    #: Resource type for the webhook. Creating a webhook requires 'read' scope on the resource the webhook is for.
    resource: Optional[WebhookResource] = None
    #: Event type for the webhook.
    event: Optional[WebhookEvent] = None
    #: Filter that defines the webhook scope.
    filter: Optional[str] = None
    #: Secret used to generate payload signature.
    secret: Optional[str] = None
    #: Status of the webhook. Use `active` to reactivate a disabled webhook.
    status: Optional[WebhookStatus] = None
    #: Date and time the webhook was created.
    created: Optional[datetime] = None
    #: Specify `org` when creating an org/admin level webhook. Supported for `meetings`, `recordings`,
    #: `convergedRecordings`, `meetingParticipants`, `meetingTranscripts`, `videoMeshAlerts`, `controlHubAlerts`,
    #: `rooms`, `messaging` and `adminBatchJobs`  (for Compliance Officers and messages with file attachments only -
    #: see `inline file DLP
    #: <https://developer.webex.com/docs/api/guides/webex-real-time-file-dlp-basics>`_) resources.
    owned_by: Optional[str] = None


class Status(str, Enum):
    active = 'active'


class WebhooksApi(ApiChild, base='webhooks'):
    """
    Webhooks
    
    For Webex for Government (FedRAMP), the following resource types are not
    available for Webhooks: meetingTranscripts.
    
    
    
    Webhooks allow your app to be notified via HTTP when a specific event occurs in Webex. For example, your app can
    register a webhook to be notified when a new message is posted into a specific room.
    
    Events trigger in near real-time allowing your app and backend IT systems to stay in sync with new content and room
    activity.
    
    Check The `Webhooks Guide
    <https://developer.webex.com/docs/api/guides/webhooks>`_ and `our blog
    
    Long result sets will be split into `pages
    <https://developer.webex.com/docs/basics#pagination>`_.
    """

    def list_webhooks(self, owned_by: str = None, **params: Any) -> Generator[Webhook, None, None]:
        """
        List Webhooks

        List all of your webhooks.

        :param owned_by: Limit the result list to org wide webhooks. Only allowed value is `org`.
        :type owned_by: str
        :return: Generator yielding :class:`Webhook` instances
        """
        if owned_by is not None:
            params['ownedBy'] = owned_by
        url = self.ep()
        return self.session.follow_pagination(url=url, model=Webhook, item_key='items', params=params)

    def create_awebhook(self, name: str, target_url: str, resource: WebhookResource, event: WebhookEvent,
                        filter: str = None, secret: str = None, owned_by: str = None) -> Webhook:
        """
        Create a Webhook

        Creates a webhook.

        To learn more about how to create and use webhooks, see The `Webhooks Guide
        <https://developer.webex.com/docs/api/guides/webhooks>`_.

        :param name: A user-friendly name for the webhook.
        :type name: str
        :param target_url: URL that receives POST requests for each event.
        :type target_url: str
        :param resource: Resource type for the webhook. Creating a webhook requires 'read' scope on the resource the
            webhook is for.
        :type resource: WebhookResource
        :param event: Event type for the webhook.
        :type event: WebhookEvent
        :param filter: Filter that defines the webhook scope. See `Filtering Webhooks
            <https://developer.webex.com/docs/api/guides/webhooks#filtering-webhooks>`_ for more information. Please note
            that if a filter of `hostEmail`, `hostUserId`, `ownerEmail` or `ownerId` is specified, `ownedBy` must be
            set to `org`.
        :type filter: str
        :param secret: Secret used to generate payload signature.
        :type secret: str
        :param owned_by: Specify `org` when creating an org/admin level webhook. Supported for `meetings`,
            `recordings`, `convergedRecordings`,`meetingParticipants`, `meetingTranscripts`, `videoMeshAlerts`,
            `controlHubAlerts`, `rooms`, `messaging` and `adminBatchJobs` (for Compliance Officers and messages with
            file attachments only - see `inline file DLP
            <https://developer.webex.com/docs/api/guides/webex-real-time-file-dlp-basics>`_) resources.
        :type owned_by: str
        :rtype: :class:`Webhook`
        """
        body: dict[str, Any] = dict()
        body['name'] = name
        body['targetUrl'] = target_url
        body['resource'] = enum_str(resource)
        body['event'] = enum_str(event)
        if filter is not None:
            body['filter'] = filter
        if secret is not None:
            body['secret'] = secret
        if owned_by is not None:
            body['ownedBy'] = owned_by
        url = self.ep()
        data = super().post(url, json=body)
        r = Webhook.model_validate(data)
        return r

    def delete_awebhook(self, webhook_id: str) -> None:
        """
        Delete a Webhook

        Deletes a webhook, by ID.

        Specify the webhook ID in the `webhookId` parameter in the URI.

        :param webhook_id: The unique identifier for the webhook.
        :type webhook_id: str
        :rtype: None
        """
        url = self.ep(f'{webhook_id}')
        super().delete(url)

    def get_webhook_details(self, webhook_id: str) -> Webhook:
        """
        Get Webhook Details

        Shows details for a webhook, by ID.

        Specify the webhook ID in the `webhookId` parameter in the URI.

        :param webhook_id: The unique identifier for the webhook.
        :type webhook_id: str
        :rtype: :class:`Webhook`
        """
        url = self.ep(f'{webhook_id}')
        data = super().get(url)
        r = Webhook.model_validate(data)
        return r

    def update_awebhook(self, webhook_id: str, name: str, target_url: str, secret: str = None, owned_by: str = None,
                        status: Status = None) -> Webhook:
        """
        Update a Webhook

        Updates a webhook, by ID. You cannot use this call to deactivate a webhook, only to activate a webhook that was
        auto deactivated.
        The fields that can be updated are `name`, `targetURL`, `secret` and `status`. All other fields, if supplied,
        are ignored.

        Specify the webhook ID in the `webhookId` parameter in the URI.

        :param webhook_id: The unique identifier for the webhook.
        :type webhook_id: str
        :param name: A user-friendly name for the webhook.
        :type name: str
        :param target_url: URL that receives POST requests for each event.
        :type target_url: str
        :param secret: Secret used to generate payload signature.
        :type secret: str
        :param owned_by: Specify `org` when creating an org/admin level webhook. Supported for `meetings`,
            `recordings`, `convergedRecordings`, `meetingParticipants`, `meetingTranscripts`, `videoMeshAlerts`,
            `controlHubAlerts`, `rooms`, `messaging` and `adminBatchJobs`  (for Compliance Officers and messages with
            file attachments only - see `inline file DLP
            <https://developer.webex.com/docs/api/guides/webex-real-time-file-dlp-basics>`_) resources.
        :type owned_by: str
        :param status: Status of the webhook. Use "active" to reactivate a disabled webhook.
        :type status: Status
        :rtype: :class:`Webhook`
        """
        body: dict[str, Any] = dict()
        body['name'] = name
        body['targetUrl'] = target_url
        if secret is not None:
            body['secret'] = secret
        if owned_by is not None:
            body['ownedBy'] = owned_by
        if status is not None:
            body['status'] = enum_str(status)
        url = self.ep(f'{webhook_id}')
        data = super().put(url, json=body)
        r = Webhook.model_validate(data)
        return r
