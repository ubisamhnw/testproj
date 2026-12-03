import uvicorn


def main() -> None:
    # import 시점에 앱(DB, 첫 관리자 등록)을 만들지 않도록 팩토리 방식으로 실행한다.
    uvicorn.run(
        "apiserver.main:create_app",
        factory=True,
        host="127.0.0.1",
        port=8000,
        reload=True,
    )
