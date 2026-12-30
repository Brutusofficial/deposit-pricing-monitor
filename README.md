# deposit-pricing-monitor

[![tests](https://github.com/Brutusofficial/deposit-pricing-monitor/actions/workflows/tests.yml/badge.svg)](https://github.com/Brutusofficial/deposit-pricing-monitor/actions/workflows/tests.yml)

**[Canlı demo](https://brutusofficial.github.io/deposit-pricing-monitor/)** · [Karar günlüğü](DECISIONS.md)

> **In English:** A decision support dashboard for Turkish lira deposit pricing, built on public
> central bank data. It converts published compound deposit rates and overnight funding rates to the
> same term, adds the cost of required reserves, and shows which source of funds is cheaper. A local
> language model writes a weekly note, which is published only if a rule-based verifier can trace
> every number in it back to the data.

TL mevduat fiyatlaması için küçük bir karar destek paneli. Bankanın mevduat toplamasının mı yoksa
TCMB'den borçlanmasının mı daha ucuza geldiğini, vade vade ve haftalık olarak gösterir. Haftanın
notunu yerel bir yapay zeka modeli yazar, her sayısı doğrulanmadan yayımlanmaz.

![Panel](images/dashboard.png)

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

## Mimari

```mermaid
flowchart LR
    EVDS[TCMB EVDS API] --> RAW[(Ham veri)]
    PPK[Politika faizi CSV] --> CLEAN
    RAW --> Q{Kalite kuralları} --> CLEAN[(Temiz veri)]
    Q --> ISSUES[(Sorun kaydı)]
    CLEAN --> CALC[Hesaplama]
    CALC --> API[FastAPI] --> UI[Panel]
    CALC --> FACTS[Bilgi listesi] --> LLM[Yerel model]
    LLM --> V{Doğrulayıcı}
    FACTS --> V
    V -- geçti --> API
    V -- "kaldı, nedeniyle birlikte" --> LLM
```

| Dosya | Görevi |
|---|---|
| `series.py`, `evds.py`, `verify.py` | Seri kataloğu, EVDS istemcisi, seri kodu doğrulaması |
| `quality.py`, `store.py`, `pipeline.py`, `schema.sql` | Kalite kuralları, veritabanı, veri hattı |
| `rates.py`, `rules.py`, `analytics.py`, `signals.py` | Faiz formülleri, mevzuat, haftalık görünüm, uyarılar |
| `facts.py`, `llm.py`, `note.py`, `verifier.py` | Modele verilen bilgiler, model, not akışı, doğrulayıcı |
| `evaluation.py` | Doğrulayıcının ve modelin ölçümü |
| `api.py`, `web/`, `export.py` | API, panel, statik demo |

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
python -m deposit_monitor export   # statik demoyu docs/ klasörüne kurar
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

### Ölçüm

**Doğrulayıcı.** Son 104 haftanın gerçek verisiyle 300 doğru not üretildi, hiçbiri reddedilmedi. Aynı
notlardan 16 hata türüyle 4.544 bozuk not üretildi, hepsi yakalandı.

**Model.** Qwen 3.5 9B son 10 hafta için not yazdı. Kurallar ve talimat geliştirilirken sonuç şöyle
değişti:

| Çalıştırma | İlk denemede geçen | Yayımlanan |
|---|---|---|
| 1 | 6 / 10 | 9 / 10 |
| 2 | 6 / 10 | 10 / 10 |
| 3 (son) | 10 / 10 | 10 / 10 |

Son çalıştırmadaki 60 cümlenin tamamı, proje kodunu kullanmayan ayrı bir hesapla karşılaştırıldı ve
sayıların hepsi tuttu. Notların tamamı [data/evaluation.json](data/evaluation.json) dosyasında.

Bu rakamlar nasıl okunmalı:

- Bozuk notları ve kuralları aynı kişi yazdı. Sonuç, kuralların tasarlandığı gibi çalıştığını gösterir,
  her hatanın yakalanacağını değil.
- Kurallar ve talimat aynı 10 hafta üzerinde iyileştirildi. 10 / 10 yeni haftalar için bir garanti
  değildir.
- 2. çalıştırmada yayımlanan bazı notlarda, doğrulayıcının kaçırdığı yanlış bir cümle türü bulundu ve
  kural eklendi ([27. karar](DECISIONS.md)). Bu yüzden not, insan kontrolünün yerine geçmez.
- Üslup denetlenmez. Örneğin bir notta hesapladığımız maliyet için "açıklanmıştır" denmiş, oysa bu
  rakamı kimse açıklamadı.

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

## Lisans

Kod [MIT lisanslıdır](LICENSE). Veriler TCMB'nin EVDS kullanım şartlarına tabidir. Panelde kullanılan
ECharts (Apache 2.0) ve Barlow yazı tipinin (OFL) lisansları `web/vendor` klasöründedir.
