"""本机麦蕊证书配置及共用的逐证书用量。"""
from dataclasses import dataclass, field
from hashlib import sha256
import re

from .sources import StockError, decode, local_bytes, location


@dataclass(frozen=True)
class Certificate:
    secret: str = field(repr=False)
    alias: str
    account: str
    limit: int

    @property
    def key(self):
        return sha256(self.secret.encode("ascii")).hexdigest()

    def balance(self, store, c, billing_day):
        used = store.read(c, f"mairui-certificate:{self.key}:{billing_day}") or 0
        return dict(alias=self.alias, account=self.account, limit=self.limit,
                    used=used, remaining=max(0, self.limit - used))


def _private(path, maximum):
    info = location(path)
    if info.st_mode & 0o077 or info.st_size > maximum:
        raise ValueError("麦蕊私有配置权限或大小无效")
    return local_bytes(path, maximum)


def read_certificates(source):
    if source is None:
        return (), None
    root = source.root
    settings = root / "mairui-certificates.json"
    try:
        if settings.exists() or settings.is_symlink():
            config = decode(_private(settings, 65536))
        elif (root / "mairui.licence").is_file():
            config = {"current": "mairui.licence", "certificates": [
                {"file": "mairui.licence", "alias": "本机证书", "account": "本机账号", "limit": 500}]}
        else:
            return (), None
        certificates = {}
        keys = set()
        for entry in config["certificates"]:
            name, alias, account, maximum = (entry[k] for k in ("file", "alias", "account", "limit"))
            if (not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}\.licence", name)
                    or not all(isinstance(s, str) and 0 < len(s.strip()) <= 40 and s.isprintable()
                               for s in (alias, account))
                    or type(maximum) is not int or not 1 <= maximum <= 1_000_000):
                raise ValueError("麦蕊证书配置无效")
            secret = _private(root / name, 128).decode("ascii").strip()
            certificate = Certificate(secret, alias.strip(), account.strip(), maximum)
            if not re.fullmatch(r"[A-Za-z0-9-]{16,80}", secret) or certificate.key in keys or name in certificates:
                raise ValueError("麦蕊证书重复或无效")
            keys.add(certificate.key)
            certificates[name] = certificate
        secrets = [cert.secret.casefold() for cert in certificates.values()]
        if any(secret in (cert.alias + " " + cert.account).casefold()
               for cert in certificates.values() for secret in secrets):
            raise ValueError("证书标识包含私有值")
        return tuple(certificates.values()), certificates[config["current"]]
    except (OSError, ValueError, TypeError, KeyError, AttributeError, StockError):
        raise StockError("stock_certificate_invalid", "麦蕊证书配置无效，请检查本机私有配置") from None


def legacy_used(store, c, billing_day):
    return store.read(c, "mairui-used:" + billing_day) or 0


def reserve(store, c, certificate, billing_day):
    key = f"mairui-certificate:{certificate.key}:{billing_day}"
    used = store.read(c, key) or 0
    if used >= certificate.limit:
        raise StockError("stock_budget", "本次证书今日额度已用完")
    if used + legacy_used(store, c, billing_day) >= certificate.limit:
        raise StockError("stock_budget", "今日有旧账用量未能归属，已达到本机可安全发送的上限")
    store.write(c, key, used + 1)
