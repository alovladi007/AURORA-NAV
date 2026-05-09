"""GraphQL API with Strawberry"""
import strawberry
from typing import List
from datetime import datetime

@strawberry.type
class Mission:
    id: int
    name: str
    mission_type: str
    status: str
    start_time: datetime
    waypoints: List[str]

@strawberry.type
class NavigationSolution:
    id: int
    mission_id: int
    time: datetime
    latitude: float
    longitude: float
    depth: float
    position_error: float

@strawberry.type
class Query:
    @strawberry.field
    def missions(self, limit: int = 10) -> List[Mission]:
        # Fetch from database
        return []

    @strawberry.field
    def mission(self, id: int) -> Mission:
        # Fetch single mission
        return None

    @strawberry.field
    def navigation_solutions(self, mission_id: int) -> List[NavigationSolution]:
        # Fetch navigation data
        return []

@strawberry.type
class Mutation:
    @strawberry.mutation
    def create_mission(self, name: str, mission_type: str) -> Mission:
        # Create new mission
        return None

schema = strawberry.Schema(query=Query, mutation=Mutation)
