import argparse
import base64
import json
import os
from pathlib import Path
from typing import Any
from urllib import request


def load_env_file(env_file: Path) -> None:
    if not env_file.exists():
        return

    for raw_line in env_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def normalize_base_url(base_url: str) -> str:
    normalized = base_url.strip().rstrip("/")
    if not normalized:
        raise ValueError("NINEROUTER_URL dang trong.")
    if not normalized.startswith("http://") and not normalized.startswith("https://"):
        raise ValueError("NINEROUTER_URL phai bat dau bang http:// hoac https://")
    return normalized


def build_headers(api_key: str | None = None) -> dict[str, str]:
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    return headers


def http_get_json(url: str, api_key: str | None = None) -> dict[str, Any]:
    req = request.Request(url=url, method="GET")
    for key, value in build_headers(api_key).items():
        req.add_header(key, value)

    with request.urlopen(req, timeout=180) as resp:
        body = resp.read().decode("utf-8")
    return json.loads(body)


def http_post_json(url: str, payload: dict[str, Any], api_key: str | None = None) -> tuple[bytes, str]:
    req = request.Request(url=url, data=json.dumps(payload).encode("utf-8"), method="POST")
    for key, value in build_headers(api_key).items():
        req.add_header(key, value)

    with request.urlopen(req, timeout=300) as resp:
        content_type = resp.headers.get("Content-Type", "")
        body = resp.read()

    return body, content_type


def cmd_discover(base_url: str, api_key: str | None) -> int:
    data = http_get_json(f"{base_url}/v1/models/image", api_key)
    models = data.get("data", [])

    if not models:
        print("Khong tim thay model image nao.")
        return 0

    print("Danh sach model image:")
    for item in models:
        model_id = item.get("id", "")
        print(f"- {model_id}")
    return 0


def cmd_generate(
    base_url: str,
    api_key: str | None,
    model: str,
    prompt: str,
    output_file: Path,
    size: str | None,
    quality: str | None,
    count: int | None,
    response_format: str,
) -> int:
    payload: dict[str, Any] = {"model": model, "prompt": prompt}
    if size:
        payload["size"] = size
    if quality:
        payload["quality"] = quality
    if count is not None:
        payload["n"] = count
    if response_format in {"url", "b64_json"}:
        payload["response_format"] = response_format

    endpoint = f"{base_url}/v1/images/generations"
    if response_format == "binary":
        endpoint = f"{endpoint}?response_format=binary"

    body, content_type = http_post_json(endpoint, payload, api_key)

    if response_format == "binary":
        output_file.parent.mkdir(parents=True, exist_ok=True)
        output_file.write_bytes(body)
        print(f"Da luu anh: {output_file.resolve()}")
        print(f"Content-Type: {content_type or 'unknown'}")
        return 0

    parsed = json.loads(body.decode("utf-8"))
    items = parsed.get("data", [])
    if not items:
        print("API tra ve khong co du lieu image.")
        print(json.dumps(parsed, ensure_ascii=False, indent=2))
        return 1

    first = items[0]
    url_value = first.get("url")
    b64_value = first.get("b64_json")

    if url_value:
        print("Image URL:")
        print(url_value)
        return 0

    if b64_value:
        output_file.parent.mkdir(parents=True, exist_ok=True)
        output_file.write_bytes(base64.b64decode(b64_value))
        print(f"Da giai ma base64 va luu: {output_file.resolve()}")
        return 0

    print("Khong tim thay truong url hoac b64_json trong response.")
    print(json.dumps(parsed, ensure_ascii=False, indent=2))
    return 1


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate image qua 9Router /v1/images/generations"
    )
    parser.add_argument(
        "--env-file",
        default=".env.9router",
        help="File env chua NINEROUTER_URL va NINEROUTER_KEY (mac dinh: .env.9router)",
    )
    parser.add_argument(
        "--url",
        default=None,
        help="Override NINEROUTER_URL",
    )
    parser.add_argument(
        "--key",
        default=None,
        help="Override NINEROUTER_KEY",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("discover", help="List model image")

    generate = subparsers.add_parser("generate", help="Generate image")
    generate.add_argument("--model", required=True, help="Model id")
    generate.add_argument("--prompt", required=True, help="Noi dung prompt")
    generate.add_argument("--size", default=None, help="Vi du: 1024x1024")
    generate.add_argument("--quality", default=None, help="Vi du: standard | hd")
    generate.add_argument("--n", type=int, default=None, help="So luong anh")
    generate.add_argument(
        "--response-format",
        default="binary",
        choices=["binary", "url", "b64_json"],
        help="Kieu response tu server",
    )
    generate.add_argument(
        "--output",
        default="out.png",
        help="Duong dan file output (dung cho binary/b64_json)",
    )

    return parser.parse_args()


def main() -> int:
    args = parse_args()

    env_file = Path(args.env_file)
    load_env_file(env_file)

    base_url = args.url or os.getenv("NINEROUTER_URL", "")
    api_key = args.key or os.getenv("NINEROUTER_KEY")
    base_url = normalize_base_url(base_url)

    if args.command == "discover":
        return cmd_discover(base_url, api_key)

    return cmd_generate(
        base_url=base_url,
        api_key=api_key,
        model=args.model,
        prompt=args.prompt,
        output_file=Path(args.output),
        size=args.size,
        quality=args.quality,
        count=args.n,
        response_format=args.response_format,
    )


if __name__ == "__main__":
    raise SystemExit(main())

