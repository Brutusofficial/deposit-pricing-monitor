# deposit-pricing-monitor

TCMB'nin herkese açık verileriyle çalışan, TL mevduat fiyatlaması için küçük bir karar destek paneli.

> Yapım aşamasında. Şu an hazır olan: EVDS bağlantısı ve seri kodu doğrulaması.

## Kurulum

Python 3.11 veya üzeri gerekir.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env      # sonra .env içine kendi EVDS anahtarını yaz
```

## Kullanım

```bash
python -m deposit_monitor verify   # her seri kodunu EVDS kataloğuyla karşılaştırır
pytest                             # testler, anahtar ve internet gerektirmez
```

## Veri kaynağı

Veriler TCMB Elektronik Veri Dağıtım Sistemi'nden (EVDS) alınır. TCMB yalnızca veri sağlayıcıdır,
buradaki hesaplama ve yorumlardan sorumlu değildir. Proje yatırım tavsiyesi içermez.
