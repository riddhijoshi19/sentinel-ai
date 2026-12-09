import httpx
from pydantic import BaseModel


class PrometheusSample(BaseModel):
    metric: dict[str, str]
    value: tuple[float, str]


class PrometheusData(BaseModel):
    resultType: str
    result: list[PrometheusSample]


class PrometheusResponse(BaseModel):
    status: str
    data: PrometheusData


class PrometheusClient:
    def __init__(
        self,
        base_url: str,
        timeout: float,
        bearer_token: str | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.bearer_token = bearer_token

    async def query(
        self,
        expression: str,
    ) -> list[PrometheusSample]:

        async with httpx.AsyncClient(
            base_url=self.base_url,
            timeout=self.timeout,
            follow_redirects=False,
            headers={"Authorization": f"Bearer {self.bearer_token}"}
            if self.bearer_token
            else None,
        ) as client:
            response = await client.get(
                "/api/v1/query",
                params={"query": expression},
            )

            response.raise_for_status()

            payload = PrometheusResponse.model_validate(response.json())

            if payload.status != "success":
                raise RuntimeError("Prometheus query failed")

            if payload.data.resultType != "vector":
                raise ValueError("Unexpected Prometheus result type")

            return payload.data.result
