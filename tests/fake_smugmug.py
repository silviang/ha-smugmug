"""A stand-in for SmugMug that checks every signature."""

from __future__ import annotations

from collections.abc import Callable
from io import BytesIO
from types import SimpleNamespace

from aiohttp import web
from oauthlib.oauth1.rfc5849 import signature
from PIL import Image

KEY, SECRET = "my-key", "my secret&+"
REQUEST = ("request-token", "request-secret")
ACCESS = ("access-token", "access-secret")
CODE = "123456"


def jpeg(width: int, height: int, color: str = "red") -> bytes:
    """Return a plain picture."""
    output = BytesIO()
    Image.new("RGB", (width, height), color).save(output, "JPEG")
    return output.getvalue()


class FakeSmugMug:
    """Serve one account with a folder, a private gallery and a few photos."""

    def __init__(self) -> None:
        """Set up the routes."""
        self.origin = ""
        self.token_ok = True
        self.reject_filters = False
        self.broken = False
        self.nickname = "silvi"
        self.photo_count = 3
        self.requests: list[str] = []
        self.app = web.Application(middlewares=[self._break])
        self.app.router.add_get("/oauth/{step}", self._oauth)
        self.app.router.add_get("/pictures/{name}", self._picture)
        self.app.router.add_get("/{path:.*}", self._api)

    @web.middleware
    async def _break(
        self, request: web.Request, handler: Callable
    ) -> web.StreamResponse:
        """Answer like a server with problems when asked to."""
        if self.broken:
            return web.Response(status=500, text="Internal error")
        return await handler(request)

    def _signed(self, request: web.Request, token: tuple[str, str] | None) -> bool:
        """Check the signature the way SmugMug does."""
        params = signature.collect_parameters(
            uri_query=request.url.raw_query_string,
            headers=dict(request.headers),
            exclude_oauth_signature=False,
            with_realm=False,
        )
        fields = dict(params)
        signed = SimpleNamespace(
            http_method="GET",
            uri=f"{self.origin}{request.raw_path}",
            params=[item for item in params if item[0] != "oauth_signature"],
            signature=fields.get("oauth_signature", ""),
        )
        return (
            fields.get("oauth_consumer_key") == KEY
            and fields.get("oauth_token") == (token[0] if token else None)
            and signature.verify_hmac_sha1(signed, SECRET, token[1] if token else "")
        )

    async def _oauth(self, request: web.Request) -> web.Response:
        if request.match_info["step"] == "getRequestToken":
            ok = self._signed(request, None) and (
                'oauth_callback="oob"' in request.headers["Authorization"]
            )
            token = REQUEST
        else:
            ok = self._signed(request, REQUEST) and (
                f'oauth_verifier="{CODE}"' in request.headers["Authorization"]
            )
            token = ACCESS
        if not ok:
            return web.Response(status=401, text="oauth_problem=rejected")
        return web.Response(
            text=f"oauth_token={token[0]}&oauth_token_secret={token[1]}"
        )

    async def _picture(self, request: web.Request) -> web.Response:
        name = request.match_info["name"]
        if name == "huge.jpg":
            return web.Response(body=b"x" * 2048)
        if name.startswith("private") and not (
            "Authorization" in request.headers and self._signed(request, ACCESS)
        ):
            return web.Response(status=403)
        width, height = (
            (int(side) for side in name.split("_")[1].split(".")[0].split("x"))
            if "_" in name
            else (150, 150)
        )
        return web.Response(body=jpeg(width, height), content_type="image/jpeg")

    def _image(self, number: int) -> dict:
        return {
            "ImageKey": f"img{number}",
            "Serial": 0,
            "Title": "" if number % 2 else f"Photo {number}",
            "FileName": f"IMG_{number}.HEIC",
            "Format": "HEIC",
            "IsVideo": number == 3,
            "Processing": False,
            "ThumbnailUrl": f"{self.origin}/pictures/private{number}.jpg",
        }

    async def _api(self, request: web.Request) -> web.Response:
        self.requests.append(request.raw_path)
        if not self.token_ok or not self._signed(request, ACCESS):
            return web.json_response({"Code": 401}, status=401)
        if self.reject_filters and "_filter" in request.query:
            return web.json_response({"Code": 400}, status=400)
        expansions = {}
        path = "/" + request.match_info["path"]
        match path:
            case "/api/v2!authuser":
                response = {
                    "User": {
                        "NickName": self.nickname,
                        "Name": "Silvi's Photos",
                        "Uris": {"Node": {"Uri": "/api/v2/node/root1"}},
                    }
                }
            case "/api/v2/node/root1!children":
                highlight = "/api/v2/highlight/node/gal1"
                expansions[highlight] = {"Image": self._image(1)}
                response = {
                    "Node": [
                        {
                            "Name": "Travel",
                            "Type": "Folder",
                            "NodeID": "fold1",
                            "Uris": {},
                        },
                        {
                            "Name": "Private gallery",
                            "Type": "Album",
                            "NodeID": "gal1",
                            "Uris": {
                                "Album": {"Uri": "/api/v2/album/alb1"},
                                "HighlightImage": {"Uri": highlight},
                            },
                        },
                        {"Name": "About", "Type": "Page", "NodeID": "p1", "Uris": {}},
                    ],
                    "Pages": {"Total": 3},
                }
            case "/api/v2/node/fold1!children":
                # SmugMug leaves the list out of an empty folder.
                response = {"Pages": {"Total": 0}}
            case "/api/v2/node/fold1":
                response = {"Node": {"Name": "Travel"}}
            case "/api/v2/album/alb1":
                response = {"Album": {"Name": "Private gallery"}}
            case "/api/v2/album/alb1!images":
                start, count = int(request.query["start"]), int(request.query["count"])
                numbers = range(1, self.photo_count + 1)[start - 1 : start - 1 + count]
                response = {
                    "AlbumImage": [self._image(number) for number in numbers],
                    "Pages": {"Total": self.photo_count},
                }
            case "/api/v2/image/img1-0":
                response = {"Image": self._image(1)}
            case "/api/v2/image/img1-0!sizedetails":
                sizes = {"Small": (400, 267), "4K": (3840, 2560), "Big": (6000, 4000)}
                response = {
                    "ImageSizeDetails": {
                        "UsableSizes": [f"ImageSize{name}" for name in sizes],
                        **{
                            f"ImageSize{name}": {
                                "Url": f"{self.origin}/pictures/private_{w}x{h}.jpg",
                                "Ext": "jpg",
                                "Width": w,
                                "Height": h,
                            }
                            for name, (w, h) in sizes.items()
                        },
                    }
                }
            case _:
                return web.json_response({"Code": 404}, status=404)
        return web.json_response(
            {"Response": response, "Expansions": expansions, "Code": 200}
        )
