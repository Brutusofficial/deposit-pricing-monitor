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

## 18. Doğrulayıcı modelin kaynak beyanına güvenmez

Modelden "bu sayı şu veriden geldi" diye etiket istemek kolay olurdu, ama etiket de yanlış olabilir.
Doğrulayıcı metindeki her sayıyı kendisi bulur ve veriyle eşleştirir.

## 19. Modeli denetleyen ikinci bir model yok

İkinci model de aynı türden hata yapabilir ve kararını açıklayamaz. Sabit kurallar her seferinde aynı
sonucu verir ve ret nedenini tek cümlede söyler.

## 20. Şüphede reddeder

Doğru bir notu boşuna reddetmenin bedeli bir deneme daha. Yanlış bir notu yayımlamanın bedeli güven.
Bu yüzden bazı doğru ama alışılmadık cümleler de reddedilebilir.

## 21. Üretilen hatalar yetmedi, elle de saldırıldı

İlk sürüm kendi ürettiğimiz bozuk notların tamamını yakalıyordu. Elle yazılan 15 sinsi cümlenin ise
8'ini kaçırdı: "1,36 puan ucuz değil", "bu hafta 2,92 puan arttı" (aslında dört haftada), "politika
faizine göre 1,36 puan ucuz" (aslında fonlamaya göre). Kurallar genişletildi, bu tür cümleler kalıcı
test oldu. Ölçüm ayrıca 306 doğru notun 6'sının boşuna reddedildiğini gösterdi: aynı hafta iki bilgi
aynı sayıya denk gelince yanlış olan seçiliyordu.

## 22. Not her okunduğunda yeniden doğrulanır

TCMB geçmiş veriyi düzeltebiliyor. Yazıldığında doğru olan not sonradan yanlış hale gelebilir.

## 23. İlk gerçek model çıktısından öğrenilenler (30 Aralık 2026, Qwen 3.5 9B)

İlk deneme reddedildi. Model, mevduatın fonlamaya göre "1,74 ile 5,69 puan arasında ucuz" olduğunu
yazmıştı. En küçük fark 1,36 puandı, yani aralık yanlıştı. İkinci deneme geçti, sayıları doğruydu
ama notu okuyunca iki zayıflık görüldü:

- **Doğru ama yanıltıcı.** Not, 1 yıla kadar vadedeki "5,69 puan ucuz" bilgisini öne çıkardı. Bu
  fark faiz indirimi beklentisini de içerir ve açıklamasız yanıltır. Uzun vadelerin farkı artık
  modele hiç verilmiyor.
- **Tekrar.** Başlık ile son cümle aynı bilgiyi veriyordu. Aynı sonucun iki kez yazılması artık ret
  nedeni.

Ders: Sayıların doğru olması yetmiyor, modele hangi bilginin verildiği de bir tasarım kararı.

## 24. Doğrulayıcının da hatası olur: doğru bir cümle iki kez reddedildi

Qwen ikinci çalıştırmada "Politika faizi %36,00 iken TCMB fonlama faizi %39,00 seviyesinde ve 3,00
puan üzerinde" yazdı. Cümle doğruydu, doğrulayıcı reddetti. Kural, kıyasın neye göre yapıldığını en
yakın kelimeden tahmin ediyordu. Artık Türkçe ekten okuyor: "politika faizinin", "fonlamasından".
Ek yoksa cümlenin son öznesine bakıyor. Cümle kalıcı test oldu.

Aynı çıktıda "0,01 puan azaldı" bilgisi de vardı: doğru ama gereksiz. 0,10 puandan küçük değişimler
artık modele verilmiyor. Bu yüzden ölçümdeki not sayısı 306'dan 300'e indi.

## 25. Modelin cevabına üst sınır

On haftalık ölçüm bir isteğin on dakikayı aşmasıyla yarıda kaldı ve o ana kadarki sonuçlar kayboldu.
Üç değişiklik yapıldı: cevap en fazla 1.200 token, istek en fazla 240 saniye ve her haftanın sonucu
anında dosyaya yazılıyor. Zaman aşımı artık bütün ölçümü değil bir denemeyi harcıyor.

## 26. Reddedilen her not elle okundu, bir hata daha çıktı

On haftalık ölçümde Qwen'in 6 notu ilk denemede geçti, 9'u üç denemede yayımlandı. Retler tek tek
veriyle karşılaştırıldı:

- **Haksız ret (13 Kasım).** 1 aya kadar ve 6 aya kadar vadenin maliyeti o hafta tesadüfen aynıydı
  (%35,28). Doğrulayıcı doğru vadeyi buluyor ama eşleştirmeyi elenmemiş listeden yapıyordu. Doğru bir
  not "aynı bilgi iki kez yazılmış" diye üç kez reddedildi. Aynı hata, iki sayı eşit olduğunda yanlış
  yönü de geçirebilirdi. Düzeltildi, iki durum için de test yazıldı.
- **Haklı ret (16 Ekim, 30 Ekim, 20 Kasım).** Model üç kez "politika faizi sabit kaldı" yazdı. Oysa ona
  yalnızca o haftanın değeri veriliyor, önceki haftaları bilmesi mümkün değil. 30 Ekim'de ifade
  üstelik yanıltıcıydı: faiz bir hafta önce %37'den %36'ya inmişti.

300 doğru not üzerindeki ölçüm bu hatayı göstermemişti, çünkü ürettiğimiz notlar yalnızca 3 aya kadar
vadeden söz ediyordu. Gerçek model çıktısı, üretilen testin görmediği yeri gösterdi.

## 27. Yayımlanmış bir notta yanlış cümle bulundu

İkinci ölçümün notları okunurken şu tür cümlenin geçtiği görüldü: "basit faiz karşılığı %35,28 oldu ve
bu oran son 4 haftada 1,15 puan azaldı". 1,15 puan, TCMB'nin yayımladığı bileşik faizin değişimiydi.
Basit faiz 0,83 puan azalmıştı. Cümle projenin tam da önlemek istediği karışıklığı yapıyordu ve ilk
okumada insan gözünden de kaçtı.

Değişim bilgisi artık maliyetten söz eden bir cümlede geçemiyor. Bu hata türü ölçüme eklendi (16. tür).

## 28. Demo hesap makinesi: aynı formül ikinci kez yazıldı, ama başıboş değil

GitHub Pages yalnızca dosya sunar, arkada Python yok. 15. karara bilinçli bir istisna yapıldı ve
senaryo formülü demo için JavaScript'te de yazıldı. İki önlem var: bütün katsayılar Python'dan
dosyayla geliyor, elle yazılmış ikinci bir kopya yok. Bir test 128 durumda iki dilin sonucunu
karşılaştırıyor. Yerel panel hâlâ yalnızca API'yi kullanıyor.
