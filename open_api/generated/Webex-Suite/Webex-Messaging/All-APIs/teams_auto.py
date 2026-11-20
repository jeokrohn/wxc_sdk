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


__all__ = ['Team', 'TeamsApi']


class Team(ApiModel):
    #: A unique identifier for the team.
    id: Optional[str] = None
    #: A user-friendly name for the team.
    name: Optional[str] = None
    #: The teams description.
    description: Optional[str] = None
    #: The date and time the team was created.
    created: Optional[datetime] = None


class TeamsApi(ApiChild, base='teams'):
    """
    Teams
    
    Teams are groups of people with a set of rooms that are visible to all members of that team. This API is used to
    manage the teams themselves. Teams are created and deleted with this API. You can also update a team to change its
    name, for example.
    
    To manage people in a team see the `Team Memberships API
    <https://developer.webex.com/docs/api/v1/team-memberships>`_.
    
    To manage team rooms see the `Rooms API
    <https://developer.webex.com/docs/api/v1/rooms>`_.
    """

    def list_teams(self, **params: Any) -> Generator[Team, None, None]:
        """
        List Teams

        Lists teams to which the authenticated user belongs.

        :return: Generator yielding :class:`Team` instances
        """
        url = self.ep()
        return self.session.follow_pagination(url=url, model=Team, item_key='items', params=params)

    def create_ateam(self, name: str, description: str = None) -> Team:
        """
        Create a Team

        Creates a team.

        The authenticated user is automatically added as a member of the team. See the `Team Memberships API
        <https://developer.webex.com/docs/api/v1/team-memberships>`_ to learn
        how to add more people to the team.

        :param name: A user-friendly name for the team.
        :type name: str
        :param description: The teams description.
        :type description: str
        :rtype: :class:`Team`
        """
        body: dict[str, Any] = dict()
        body['name'] = name
        if description is not None:
            body['description'] = description
        url = self.ep()
        data = super().post(url, json=body)
        r = Team.model_validate(data)
        return r

    def delete_ateam(self, team_id: str) -> None:
        """
        Delete a Team

        Deletes a team, by ID.

        Specify the team ID in the `teamId` parameter in the URI.

        :param team_id: The unique identifier for the team.
        :type team_id: str
        :rtype: None
        """
        url = self.ep(f'{team_id}')
        super().delete(url)

    def get_team_details(self, team_id: str, description: str = None) -> Team:
        """
        Get Team Details

        Shows details for a team, by ID.

        Specify the team ID in the `teamId` parameter in the URI.

        :param team_id: The unique identifier for the team.
        :type team_id: str
        :param description: The teams description.
        :type description: str
        :rtype: :class:`Team`
        """
        params: dict[str, Any] = dict()
        if description is not None:
            params['description'] = description
        url = self.ep(f'{team_id}')
        data = super().get(url, params=params)
        r = Team.model_validate(data)
        return r

    def update_ateam(self, team_id: str, name: str, description: str = None) -> Team:
        """
        Update a Team

        Updates details for a team, by ID.

        Specify the team ID in the `teamId` parameter in the URI.

        :param team_id: The unique identifier for the team.
        :type team_id: str
        :param name: A user-friendly name for the team.
        :type name: str
        :param description: The teams description.
        :type description: str
        :rtype: :class:`Team`
        """
        body: dict[str, Any] = dict()
        body['name'] = name
        if description is not None:
            body['description'] = description
        url = self.ep(f'{team_id}')
        data = super().put(url, json=body)
        r = Team.model_validate(data)
        return r
