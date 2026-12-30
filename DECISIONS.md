# Karar günlüğü

Her kayıt: ne seçildi, neden, neyden vazgeçildi.

## 1. Mevduat faizi, fonlama maliyetiyle karşılaştırılmadan önce basit faize çevrilir

TCMB mevduat ve kredi faizlerini yıllık bileşik (efektif) yayımlıyor. AOFM, TLREF ve politika faizi
ise basit faiz. Doğrudan çıkarma yanlış spread verir. Bu yüzden katalogdaki her serinin bir `basis`
alanı var ve hesaplama katmanı bu alana bakar.

Kaynak: TCMB "Mevduat Faiz Oranları" ve "Kredi Faiz Oranları" metaveri belgeleri (27.04.2026).

## 2. Politika faizi ile fonlama maliyeti ayrı tutulur

`TP.APIFON4` bazen politika faizi sanılıyor. Oysa TCMB'nin ortalama fonlama maliyeti (AOFM).
Bankalar gecelik faizden fonlandığında ikisi birbirinden ayrılır. Panelde ikisi de gösterilecek.

## 3. Seri kodları kullanılmadan önce doğrulanır

Yanlış kod hata vermez, sessizce başka bir seriyi getirir. `verify` komutu her kod için dört şeye
bakar: kod var mı, resmi adı beklediğimiz seri mi, hâlâ güncelleniyor mu, son değer makul mü.

## 4. EVDS için hazır paket yerine küçük bir istemci

Gereken yalnızca iki uç nokta. Kendi istemcimiz sayesinde anahtar sadece başlıkta ve sadece resmi
adrese gidiyor (yönlendirmeler kapalı). 1000 satır sınırına gelinirse veri sessizce eksik kalmıyor,
hata veriyor. TCMB'nin resmi EVDS MCP hizmeti de var, ama veri hattının her çalışmada aynı sonucu
vermesi gerektiği için araya dil modeli koymadık.

## 5. Ham veri silinmez, temiz veri her seferinde yeniden kurulur

TCMB geçmiş haftaları düzeltebiliyor. Ham tabloya yalnızca ekleme yapılır, bu sayede hangi değeri
ne zaman gördüğümüz belli olur. Temiz tablo ham veriden baştan üretilir. Bir kuralı değiştirmek
için veriyi yeniden indirmek gerekmez.

## 6. Olağandışı değer silinmez, işaretlenir

Kuralları 2022-2026 verisiyle denedik. "Sıçrama" uyarıları Haziran-Ağustos 2023 faiz artışlarına ve
Mart 2025 dalgasına denk geldi. Aykırı değer diye silseydik en önemli haftaları kaybederdik. Yalnızca
imkansız değerler (okunamayan, aralık dışı, ileri tarihli) dışarıda bırakılır. Eksik hafta da
doldurulmaz, uyarı olarak gösterilir.

## 7. Uzun dönemler 1 Ocak'ta bölünür

EVDS bir istekte en fazla 1000 satır veriyor. İlk sürüm dönemi 900 günlük parçalara bölüyordu.
Gerçek veriyle denemede, ay ortasına denk gelen kesimin aynı ayı iki parçada birden getirebileceği
görüldü. Kesim artık takvim yılı başında.

## 8. SQLite

Birkaç bin satır, tek kullanıcı, kurulum gerektirmeyen tek dosya. DuckDB büyük analitik sorgular
için daha uygun olurdu, burada öyle bir yük yok.

## 9. Ortak ölçü: vadeye karşılık gelen basit faiz

Şube fiyatı böyle söylenir ("32 gün, %38"). Bileşik mevduat faizi bu ölçüye indirilir, gecelik
fonlama da aynı vade boyunca yenilenerek bu ölçüye çıkarılır. İlk plandaki tablo yalnızca mevduatı
dönüştürüyordu ve farkı -1,25 gösteriyordu. Doğrusu -1,91. Formül, TCMB metaverisindeki dört
örnekle test ediliyor.

## 10. Zorunlu karşılık maliyete dahil

Toplanan 100 TL'nin 17 TL'si TCMB'de kalır ve AOFM'nin %90'ı kadar getiri alır. Maliyet, kalan 83
TL'ye bölünür. Kurallar `rules.py` içinde kaynağıyla duruyor. Kaynak: Zorunlu Karşılıklar Hakkında
Tebliğ (2013/15) ve TCMB duyurusu 2026-52.

## 11. Vade varsayımı açıkça gösterilir

TCMB vade diliminin içindeki ortalama günü yayımlamıyor. Her dilim için bir gün sayısı varsaydık ve
dilimin en kısa ve en uzun gününde de hesapladık. 3 aya kadar vadede fark -1,36 ile -1,24 arasında
kalıyor, yani sonuç bu varsayıma duyarlı değil.

## 12. Geleceği görmek yok

Enflasyon, ait olduğu aydan sonra açıklanır. Geçmiş haftalar yalnızca o gün bilinen enflasyonu
kullanır. Yoksa panel, karar anında kimsenin bilmediği bir sayıyla hesap yapmış olurdu.

## 13. Sinyaller sabit kurallarla üretilir

Dört haftada 1 puanlık değişim, dört haftalık seri, yön değişimi, ters vade eğrisi, politika faizi
ile fiili fonlama farkı. Model yok, çünkü karar verici uyarının nedenini tek cümlede görebilmeli.

## 14. Dashboard: tek HTML sayfası ve ECharts, Next.js değil

Tek ekran ve birkaç etkileşim için derleme adımı, Node ve ikinci bir proje gerekmiyor. Aynı dosyalar
hem FastAPI'den hem GitHub Pages'ten sunulabilir. Çok sayfalı, girişli bir ürün olsaydı Next.js
mantıklı olurdu.

## 15. Hesap yalnızca Python'da

Sayfa sayı üretmez, API'den geleni gösterir. Senaryo kaydırıcıları da her seferinde API'ye sorar. Aynı
formülü iki dilde yazmak, birinin sessizce yanlış kalması demektir.

## 16. Ekran bir çalışma aracı gibi kurulur

İlk sürüm dört eşit kutu, büyük bir manşet ve kaydırıcılardan oluşuyordu, hazır şablona benziyordu.
[impeccable](https://github.com/pbakaus/impeccable) kılavuzundaki "Operate" ilkelerine göre yeniden
kuruldu:

- **Tek tablo.** Sayılar ve karşılaştırma çizgisi aynı satırda. Önce grafik ve gizli tablo ayrıydı.
- **Renk anlam taşır.** Mavi mevduat, kırmızı TCMB fonlaması, sarı yalnızca seçili vade. "Ucuz" ve
  "pahalı" renkle değil yazıyla söylenir.
- **Hesap makinesi kaydırıcı değil, sayı kutusu.** Fiyat veren kişi 37,75 yazmak ister. Ok tuşları
  çeyrek puan artırır.
- **Yalnızca açık tema.** Ekran gündüz, ofiste kullanılacak.
- **Yazı tipi Barlow.** Dar, rakamları eşit genişlikte ve sıfırı çizgisiz.

## 17. API veritabanını salt okunur açar

Hiçbir istek veriyi değiştiremez. Sunucu yalnızca bu bilgisayardan erişilen 127.0.0.1 adresinde
çalışır. Senaryo girdileri aralık dışıysa 422 döner.
