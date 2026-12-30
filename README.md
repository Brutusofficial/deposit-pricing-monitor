# deposit-pricing-monitor

TCMB'nin herkese açık verileriyle çalışan, TL mevduat fiyatlaması için küçük bir karar destek paneli.

> Yapım aşamasında. Şu an hazır olan: veri hattı, hesaplama, API, dashboard ve doğrulanan haftalık not.

## Neden basit çıkarma yetmiyor?

TCMB mevduat faizini yıllık bileşik yayımlıyor, fonlama maliyeti (AOFM) ise gecelik basit faiz.
18 Aralık 2026 haftası, 3 aya kadar vade, 32 günlük:

| | Mevduat | TCMB fonlaması | Fark |
|---|---|---|---|
| Dönüştürmeden | %44,97 | %39,00 | +5,97 (mevduat pahalı görünür) |
| İkisi de 32 günlük basit faiz | %37,75 | %39,65 | -1,91 |
| Zorunlu karşılık dahil | %38,29 | %39,65 | -1,36 (mevduat ucuz) |

2019'dan bu yana 416 haftanın 172'sinde dönüştürülmemiş fark ters yönü gösteriyor. Fonlamanın
gecelik değil haftalık yenilendiği varsayılırsa bu sayı 159.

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
python -m deposit_monitor report   # güncel durumu yazar, anahtar gerektirmez
python -m deposit_monitor serve    # panel: http://127.0.0.1:8000  API belgesi: /docs
python -m deposit_monitor note     # yerel model haftalık notu yazar, doğrulayıcı denetler
python -m deposit_monitor evaluate # doğrulayıcıyı ölçer, --model eklenirse modeli de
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

## Yapay zeka notu ve doğrulayıcı

Yerel bir model (varsayılan Qwen 3.5 9B, Ollama) haftanın notunu JSON olarak yazar. Not ancak
doğrulayıcıdan geçerse yayımlanır. Doğrulayıcı model kullanmaz, sabit kurallarla çalışır:

1. Nottaki her sayı veride var mı?
2. Birim doğru mu? Oran % ile, fark puan ile yazılır.
3. Sayı doğru faize, vadeye, döneme ve kıyasa mı ait? "Politika faizi %39,00" reddedilir, çünkü
   39,00 gerçek bir sayıdır ama fonlama faizidir.
4. Yön doğru mu? Arttı ya da azaldı, ucuz ya da pahalı.
5. Verinin desteklemediği iddia var mı? Neden, tahmin, öneri, rekor, yorum.

Ret nedeni modele geri gönderilir, en fazla üç deneme yapılır. Yayımlanan not her açılışta yeniden
doğrulanır. TCMB veriyi düzeltirse eski not kendiliğinden kalkar.

**Ölçüm:** Son 104 haftanın gerçek verisiyle 300 doğru not üretildi, hiçbiri reddedilmedi. Aynı
notlardan 15 hata türüyle 4.244 bozuk not üretildi, hepsi yakalandı. Hataları ve kuralları aynı kişi
yazdığı için bu sonuç kuralların tasarlandığı gibi çalıştığını gösterir, modelin yapabileceği her
hatanın yakalanacağını değil.

## API

| Uç | Ne verir |
|---|---|
| `GET /api/snapshot` | Son hafta: ana faizler, vade tablosu, uyarılar |
| `GET /api/note` | Haftalık not, yalnızca hâlâ veriyle uyuşuyorsa |
| `GET /api/history/{vade}` | Bir vadenin haftalık geçmişi, tüm faizler aynı ölçüde |
| `GET /api/scenario?days=32&rate=38` | Marj, başabaş faiz ve müşterinin net getirisi |
| `GET /api/series/{seri}` | TCMB'nin yayımladığı haliyle bir seri |
| `GET /api/quality` | Dışarıda bırakılan veya işaretlenen değerler |

## Sınırlar

- Hesap TMSF primi, işletme gideri ve BSMV'yi içermez.
- Zorunlu karşılık etkisi yalnızca 26 Kasım 2026 sonrası için hesaplanır. Önceki oranların tarihçesi
  toplanmadı.
- Fonlama, AOFM'nin vade boyunca sabit kaldığını varsayar. Uzun vadelerde fark, faiz indirimi
  beklentisini de içerir. 1 yıla kadar vadedeki -5,69 puan "ucuz fonlama" diye okunmamalıdır.
- Veriler sektör ortalamasıdır, tek bir bankanın fiyatı değildir.

## Veri kaynağı

`data/policy_rate.csv`, TCMB'nin [1 Hafta Repo](https://www.tcmb.gov.tr/wps/wcm/connect/TR/TCMB+TR/Main+Menu/Temel+Faaliyetler/Para+Politikasi/Merkez+Bankasi+Faiz+Oranlari/1+Hafta+Repo)
sayfasındaki tablodan alınmıştır. Tarihler kararın açıklandığı değil, yürürlüğe girdiği gündür.

Veriler TCMB Elektronik Veri Dağıtım Sistemi'nden (EVDS) alınır. TCMB yalnızca veri sağlayıcıdır,
buradaki hesaplama ve yorumlardan sorumlu değildir. Proje yatırım tavsiyesi içermez.
