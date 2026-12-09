# 웹 서버

Flask로 웹 상황도에서 요청한 지형 타일을 제공한다.

## 실행

`command-center/server` 디렉터리에서 실행한다.

```powershell
python -m pip install -r requirements.txt
python -m flask --app app run
```

기본 타일 폴더는 `assets/maps/terrain/tiles/`이다. 배포 환경에서 위치를 바꾸려면 `UTCS_TERRAIN_TILE_DIR`에 절대 경로를 지정한다.

## 지도 타일 API

`GET /api/maps/terrain/tiles/{code}.png?layer={layer}`에 필요한 타일 코드와 이미지 종류를 넣는다. 요청 본문은 없으며, `layer`를 생략하면 위성 이미지를 반환한다.

| `layer` | 이미지 | 예시 요청 |
| --- | --- | --- |
| `satellite` | 위성 PNG, 256×256 | `GET /api/maps/terrain/tiles/DBC.png?layer=satellite` |
| `topographic` | 육도 PNG, 256×256 | `GET /api/maps/terrain/tiles/DBC.png?layer=topographic` |
| `height` | 고도 PNG, 513×513, 16비트 원본 샘플 | `GET /api/maps/terrain/tiles/DBC.png?layer=height` |

고도맵을 제공하는 상세 타일은 `AAD`, `ABD`, `CBC`, `CCB`, `DBC`다. 서버의 기존 고도 파일명은 `DBC_heigtht.png` 형식이다.

| 코드 | 레벨 | 예시 요청 | 서버 파일 |
| --- | --- | --- | --- |
| `root` | 0 | `GET /api/maps/terrain/tiles/root.png` | `tiles/root_satellite.png` |
| `A`, `B`, `C`, `D` | 1 | `GET /api/maps/terrain/tiles/A.png` | `tiles/A/A_satellite.png` |
| 대문자 `A–D` 두 글자 | 2 | `GET /api/maps/terrain/tiles/AB.png` | `tiles/A/B/AB_satellite.png` |
| 대문자 `A–D` 세 글자 | 3 | `GET /api/maps/terrain/tiles/DBC.png` | `tiles/D/B/C/DBC_satellite.png` |

각 레벨에서 `A`는 좌상단, `B`는 우상단, `C`는 좌하단, `D`는 우하단이다. 웹은 카메라의 줌에 맞는 레벨을 선택하고 화면에 필요한 타일을 각각 요청해 이어 그린다.

- `200 OK` 응답 본문에 `image/png` 바이너리를 반환한다.
- 지원하지 않는 `layer` 값에는 `400 Bad Request`를 반환한다.
- 코드 형식이 잘못됐거나 요청한 레이어 파일이 없으면 `404 Not Found`를 반환한다.
- 브라우저가 `ETag`로 재검증할 때 파일이 같으면 `304 Not Modified`를 반환할 수 있다.

## 테스트

```powershell
python -m unittest discover -s tests -v
```
