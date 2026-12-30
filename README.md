# deposit-pricing-monitor

TCMB'nin herkese açık verileriyle çalışan, TL mevduat fiyatlaması için küçük bir karar destek paneli.

> Yapım aşamasında. Şu an hazır olan: EVDS bağlantısı, seri kodu doğrulaması ve veri hattı.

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
python -m deposit_monitor update   # yeni veriyi indirir, temiz tabloları yeniden kurar
pytest                             # testler, anahtar ve internet gerektirmez
```

Komutlar proje klasöründen çalıştırılır. Veritabanı `data/monitor.db` dosyasıdır ve git'e girmez.

## Veri hattı

```
EVDS -> raw_observations -> kalite kuralları -> observations
                                   |
                                   +-> quality_issues
```

| Kural | Sonuç |
|---|---|
| Okunamayan, aralık dışı veya ileri tarihli değer | Hata: temiz tabloya alınmaz |
| Olağandışı sıçrama, eksik dönem, güncellenmeyen seri | Uyarı: değer kalır, işaretlenir |
| Politika faizi dosyası ile aylık BIS serisi uyuşmuyor | Uyarı |

## Veri kaynağı

`data/policy_rate.csv`, TCMB'nin [1 Hafta Repo](https://www.tcmb.gov.tr/wps/wcm/connect/TR/TCMB+TR/Main+Menu/Temel+Faaliyetler/Para+Politikasi/Merkez+Bankasi+Faiz+Oranlari/1+Hafta+Repo)
sayfasındaki tablodan alınmıştır. Tarihler kararın açıklandığı değil, yürürlüğe girdiği gündür.

Veriler TCMB Elektronik Veri Dağıtım Sistemi'nden (EVDS) alınır. TCMB yalnızca veri sağlayıcıdır,
buradaki hesaplama ve yorumlardan sorumlu değildir. Proje yatırım tavsiyesi içermez.
