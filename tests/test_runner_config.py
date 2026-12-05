from cryptography.fernet import Fernet

from mhy_web.db import connect, init_db
from mhy_web.repository import create_account, decrypt_account_credentials, get_account_row
from mhy_web.runner import build_legacy_config
from mhy_web.schemas import AccountCreateIn, CredentialsIn


def test_build_legacy_config_maps_account_credentials_and_tasks(tmp_path):
    key = Fernet.generate_key().decode()
    from mhy_web.security import SecretBox

    box = SecretBox.from_keys([key])
    conn = connect(tmp_path / "runner.db")
    init_db(conn)
    payload = AccountCreateIn(
        display_name="runner",
        credentials=CredentialsIn(
            cn_cookie="cookie_token_v2=cn;",
            stoken="stoken-value",
            os_cookie="ltoken_v2=os;",
            stuid="10001",
            mid="mid-1",
            cloud_genshin_cn_token="cloud-cn",
            cloud_zzz_cn_token="cloud-zzz",
            cloud_genshin_os_token="cloud-os",
        ),
    )
    account_id = create_account(conn, box, payload)
    row = get_account_row(conn, account_id)
    credentials = decrypt_account_credentials(box, row)
    cfg = build_legacy_config(row, credentials)
    conn.close()

    assert cfg["account"]["cookie"] == "cookie_token_v2=cn;"
    assert cfg["account"]["stoken"] == "stoken-value"
    assert cfg["account"]["stuid"] == "10001"
    assert cfg["account"]["mid"] == "mid-1"
    assert cfg["games"]["os"]["cookie"] == "ltoken_v2=os;"
    assert cfg["cloud_games"]["cn"]["genshin"]["token"] == "cloud-cn"
    assert cfg["cloud_games"]["cn"]["zzz"]["token"] == "cloud-zzz"
    assert cfg["cloud_games"]["os"]["genshin"]["token"] == "cloud-os"
    assert cfg["games"]["cn"]["genshin"]["checkin"] is True
    assert cfg["games"]["cn"]["honkai_sr"]["checkin"] is False


def test_persist_refreshed_credentials_does_not_blank_identity_after_stoken_error(tmp_path):
    from mhy_web.runner import _persist_refreshed_credentials
    from mhy_web.security import SecretBox
    import yaml

    key = Fernet.generate_key().decode()
    box = SecretBox.from_keys([key])
    conn = connect(tmp_path / "runner-persist.db")
    init_db(conn)
    account_id = create_account(conn, box, AccountCreateIn(
        display_name="runner",
        credentials=CredentialsIn(cn_cookie="cookie_token_v2=cn;", stoken="stoken-value", stuid="10001", mid="mid-1"),
    ))
    yaml_path = tmp_path / "config.yaml"
    yaml_path.write_text(yaml.safe_dump({"account": {"cookie": "cookie_token_v2=cn;", "stoken": "StokenError", "stuid": "", "mid": ""}}), encoding="utf-8")

    _persist_refreshed_credentials(conn, box, account_id, yaml_path)
    row = get_account_row(conn, account_id)
    credentials = decrypt_account_credentials(box, row)
    assert row["stuid"] == "10001"
    assert row["mid"] == "mid-1"
    assert credentials["stoken"] == "stoken-value"
    conn.close()
