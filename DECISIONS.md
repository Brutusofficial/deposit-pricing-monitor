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
