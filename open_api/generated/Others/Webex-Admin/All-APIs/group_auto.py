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


__all__ = ['GroupResponse', 'GroupsApi', 'GroupsCollectionResponse', 'Member', 'PatchMemberWithOperation',
           'PostMember']


class Member(ApiModel):
    #: Person ID of the group member.
    id: Optional[str] = None
    #: Member type.
    type: Optional[str] = None
    display_name: Optional[str] = None


class PostMember(ApiModel):
    #: Person ID.
    id: Optional[str] = None


class PatchMemberWithOperation(ApiModel):
    #: Person ID.
    id: Optional[str] = None
    #: Operation type. Either `add` or `delete`. The default operation is `add` if no operation is specified.
    operation: Optional[str] = None


class GroupResponse(ApiModel):
    #: A unique identifier for the group.
    id: Optional[str] = None
    #: The name of the group.
    display_name: Optional[str] = None
    #: The ID of the organization to which this group belongs.
    org_id: Optional[str] = None
    #: The timestamp indicating creation date/time of group
    created: Optional[datetime] = None
    #: The timestamp indicating lastModification time of group
    last_modified: Optional[datetime] = None
    member_size: Optional[int] = None
    #: An array of members
    members: Optional[list[Member]] = None


class GroupsCollectionResponse(ApiModel):
    #: Total number of groups returned in the response.
    total_results: Optional[int] = None
    start_index: Optional[int] = None
    items_per_page: Optional[int] = None
    #: An array of group objects.
    groups: Optional[list[GroupResponse]] = None


class GroupsApi(ApiChild, base='groups'):
    """
    Groups
    
    Groups contain a collection of members in Webex. A member represents a Webex user. A group is used to assign
    templates and settings to the set of members contained in a group.  To create and manage a group, including adding
    and removing members from a group, an auth token containing the `identity:groups_rw` is required.  Searching and
    viewing members of a group requires an auth token with a scope of `identity:groups_read`.
    
    To learn more about managing people to use as members in the /groups API please refer to the `People API
    <https://developer.webex.com/docs/api/v1/people>`_.
    """

    def list_and_search_groups(self, filter: str = None, attributes: str = None, sort_by: str = None,
                               sort_order: str = None, include_members: bool = None, start_index: int = None,
                               count: int = None, org_id: str = None) -> GroupsCollectionResponse:
        """
        List and Search Groups

        List groups in your organization.

        * Set the `includeMembers` parameter to `true` to return group members. The total number of members returned is
        limited to 500.

        * Use the `startIndex` and `count` parameters to page through result set.

        * To search for a specific group use the `filter` parameter.

        * Use `sortBy` parameter to sort the responses by `id` or `displayName`.

        :param filter: Searches the group by `displayName` with an operator and a value.  The available operators are
            `eq` (equal) and `sw` (starts with).  Only `displayName` can be used to filter results.
        :type filter: str
        :param attributes: The attributes to return.
        :type attributes: str
        :param sort_by: Sort the results based by group `displayName`.
        :type sort_by: str
        :param sort_order: Sort results alphabetically by group display name, in ascending or descending order.
        :type sort_order: str
        :param include_members: Optionally return group members in the response. The maximum number of members returned
            is 500.
        :type include_members: bool
        :param start_index: The index to start for group pagination.
        :type start_index: int
        :param count: Specifies the desired number of search results per page.
        :type count: int
        :param org_id: List groups in this organization. Only admin users of another organization (such as partners)
            may use this parameter.
        :type org_id: str
        :rtype: :class:`GroupsCollectionResponse`
        """
        params: dict[str, Any] = dict()
        if org_id is not None:
            params['orgId'] = org_id
        if filter is not None:
            params['filter'] = filter
        if attributes is not None:
            params['attributes'] = attributes
        if sort_by is not None:
            params['sortBy'] = sort_by
        if sort_order is not None:
            params['sortOrder'] = sort_order
        if include_members is not None:
            params['includeMembers'] = str(include_members).lower()
        if start_index is not None:
            params['startIndex'] = start_index
        if count is not None:
            params['count'] = count
        url = self.ep()
        data = super().get(url, params=params)
        r = GroupsCollectionResponse.model_validate(data)
        return r

    def create_agroup(self, display_name: str, description: str = None, members: list[PostMember] = None,
                      org_id: str = None) -> GroupResponse:
        """
        Create a Group

        Create a new group for a given organization. The group may optionally be created with group members.

        :param display_name: The name of the group.
        :type display_name: str
        :param description: Description of the group.
        :type description: str
        :param members: An array of members. Maximum of 500 members can be provided. To add more members, use the
            `Update a Group
            <https://developer.webex.com/docs/api/v1/groups/update-a-group>`_ API to add additional members.
        :type members: list[PostMember]
        :param org_id: The ID of the organization to which this group belongs. If not specified, the organization ID
            from the OAuth token is used.
        :type org_id: str
        :rtype: :class:`GroupResponse`
        """
        body: dict[str, Any] = dict()
        body['displayName'] = display_name
        if org_id is not None:
            body['orgId'] = org_id
        if description is not None:
            body['description'] = description
        if members is not None:
            body['members'] = TypeAdapter(list[PostMember]).dump_python(members, mode='json', by_alias=True, exclude_none=True)
        url = self.ep()
        data = super().post(url, json=body)
        r = GroupResponse.model_validate(data)
        return r

    def delete_agroup(self, group_id: str) -> None:
        """
        Delete a Group

        Remove a group from the system.

        Specify the group ID in the `groupId` parameter in the URI.

        :param group_id: A unique identifier for the group.
        :type group_id: str
        :rtype: None
        """
        url = self.ep(f'{group_id}')
        super().delete(url)

    def get_group_details(self, group_id: str, include_members: bool = None) -> GroupResponse:
        """
        Get Group Details

        Get details for a group, by ID.

        Optionally, the members may be retrieved with this request. The maximum number of members returned is 500.

        :param group_id: A unique identifier for the group.
        :type group_id: str
        :param include_members: Include the members as part of the response.
        :type include_members: bool
        :rtype: :class:`GroupResponse`
        """
        params: dict[str, Any] = dict()
        if include_members is not None:
            params['includeMembers'] = str(include_members).lower()
        url = self.ep(f'{group_id}')
        data = super().get(url, params=params)
        r = GroupResponse.model_validate(data)
        return r

    def update_agroup(self, group_id: str, display_name: str = None, description: str = None,
                      members: list[PatchMemberWithOperation] = None) -> GroupResponse:
        """
        Update a Group

        Update the group details, by ID.

        Specify the group ID in the `groupId` parameter in the URI.

        :param group_id: A unique identifier for the group.
        :type group_id: str
        :param display_name: The name of the group.
        :type display_name: str
        :param description: Description of the group.
        :type description: str
        :param members: An array of members operations.
        :type members: list[PatchMemberWithOperation]
        :rtype: :class:`GroupResponse`
        """
        body: dict[str, Any] = dict()
        if display_name is not None:
            body['displayName'] = display_name
        if description is not None:
            body['description'] = description
        if members is not None:
            body['members'] = TypeAdapter(list[PatchMemberWithOperation]).dump_python(members, mode='json', by_alias=True, exclude_none=True)
        url = self.ep(f'{group_id}')
        data = super().patch(url, json=body)
        r = GroupResponse.model_validate(data)
        return r

    def get_group_members(self, group_id: str, start_index: int = None, count: int = None) -> GroupResponse:
        """
        Get Group Members

        Gets the members of a group.

        * The default maximum members returned is 500.

        * Control parameters is available to page through the members and to control the size of the results.

        :param group_id: A unique identifier for the group.
        :type group_id: str
        :param start_index: The index to start for group pagination.
        :type start_index: int
        :param count: Non-negative integer that specifies the desired number of search results per page. Maximum value
            for the count is 500.
        :type count: int
        :rtype: :class:`GroupResponse`
        """
        params: dict[str, Any] = dict()
        if start_index is not None:
            params['startIndex'] = start_index
        if count is not None:
            params['count'] = count
        url = self.ep(f'{group_id}/members')
        data = super().get(url, params=params)
        r = GroupResponse.model_validate(data)
        return r
