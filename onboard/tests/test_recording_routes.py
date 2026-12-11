"""외부 서버 실행 없이 기록용 라우팅과 미구현 상태를 검증한다."""

import unittest
from io import BytesIO

from flask import Flask

from onboard.app import create_app
from onboard.src.api import (
    register_test_stub_blueprints,
)


class RecordingRoutesTest(unittest.TestCase):
    """기록용 Blueprint의 HTTP 라우팅 테스트."""

    def setUp(self):
        """독립적인 Flask 테스트 클라이언트를 생성한다."""
        app = create_app()
        app.config["TESTING"] = True
        self.client = app.test_client()

    def test_unimplemented_routes_return_501(self):
        """기록용 경로는 아직 데이터를 처리하지 않는다."""
        for path in (
            "/info",
            "/collision",
            "/update_obstacle",
            "/update_bullet",
            "/stereo_image",
        ):
            with self.subTest(path=path):
                response = self.client.post(path)
                self.assertEqual(response.status_code, 501)

    def test_wrong_method_returns_405(self):
        """지원하지 않는 HTTP 메서드는 거절한다."""
        self.assertEqual(self.client.get("/collision").status_code, 405)

    def test_stereo_upload_logs_left_and_right_byte_counts(self):
        app = create_app()
        with self.assertLogs(app.logger, level="WARNING") as log:
            response = app.test_client().post(
                "/stereo_image",
                data={
                    "left_image": (BytesIO(b"123"), "left.jpg"),
                    "right_image": (BytesIO(b"45678"), "right.jpg"),
                },
            )

        self.assertEqual(response.status_code, 501)
        self.assertIn("left_image_bytes=3 right_image_bytes=5", log.output[0])

    def test_movement_route_is_registered_in_normal_app(self):
        client = create_app().test_client()
        response = client.post("/get_action")
        self.assertEqual(response.status_code, 501)
        self.assertEqual(client.get("/get_action").status_code, 405)

    def test_other_interfaces_remain_unregistered(self):
        """제어 및 다른 미등록 인터페이스는 활성화하지 않는다."""
        for method, path in (
            ("GET", "/init"),
            ("GET", "/start"),
            ("POST", "/detect"),
            ("POST", "/set_destination"),
        ):
            with self.subTest(path=path):
                self.assertEqual(
                    self.client.open(path, method=method).status_code, 404
                )


class PlaceholderRoutesTest(unittest.TestCase):
    """미구현 경로의 독립 HTTP 테스트."""

    def test_documented_placeholder_routes_return_501(self):
        """테스트 전용 경로는 요청을 처리하지 않고 501을 반환한다."""
        app = Flask(__name__)
        app.config["TESTING"] = True
        register_test_stub_blueprints(app)
        client = app.test_client()
        for method, path in (
            ("GET", "/init"),
            ("GET", "/start"),
            ("POST", "/detect"),
            ("POST", "/set_destination"),
        ):
            with self.subTest(path=path):
                self.assertEqual(client.open(path, method=method).status_code, 501)

    def test_test_only_registration_rejected(self):
        """일반 앱에는 미구현 제어 경로를 등록할 수 없다."""
        app = Flask(__name__)
        with self.assertRaises(RuntimeError):
            register_test_stub_blueprints(app)
