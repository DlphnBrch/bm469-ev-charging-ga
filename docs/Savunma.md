# BM469 · Sunum ve savunma notları

[Projeye dön](../README.md) · [Algoritmayı adım adım incele](Algoritma.md) · [Deney tablosunu aç](deneyler/summary.csv)

## Sekiz dakikalık anlatım önerisi

| Süre | Ne gösterelim? | Ana fikir |
|---|---|---|
| 0–1 dk | Otopark ve güç sınırı | Altı araç aynı anda 42 kW çekiyor. 35 kW sınırında en az birinin başlangıcı değişmeli. |
| 1–2 dk | Verinin seçimi | 214 oturumdan 207'si tek başına süreye sığıyor. İlk 25 kayıtta bu sayı 24. |
| 2–3 dk | Kromozom | Her gen belirli bir aracın başlangıç dilimi. İki araç aynı anda başlayabilir. |
| 3–4 dk | Elle yazılan operatörler | Sunumda ilk üç geni A'dan, son iki geni B'den al. Üçüncü aracı 8. dilimden 5. dilime kaydır. |
| 4–5 dk | Onarım ve geçerlilik | En erken başlama planında pik güç 105 kW. Onarım bu örnekte gücü 35 kW'a indiriyor. |
| 5–6 dk | FCFS ve EDF | İlk grupta önce tamamlanan oturumları karşılaştır. İkinci grupta herkes tam hizmet verdiği için maliyetleri karşılaştır. |
| 6–7 dk | On tekrarın sonuçları | Referans ayar 8, %10 mutasyon 10 tekrarda alt sınıra ulaştı. |
| 7–8 dk | Sonucun sınırları | 29 araçta en ucuz başlangıçların gerektirdiği kapasiteyi tahtada hesapla. |

**Açılış cümlesi.** “Araçların geliş ve ayrılış saatleri elimizde. Her araca
gereken enerjiyi zamanında verirken otoparkın aynı anda çektiği gücü 35 kW
ile sınırlamak istiyoruz. Başlangıç saatlerini seçerek elektrik maliyetini
ne kadar düşürebiliriz?”

## Kısa canlı gösterim

Komutları proje klasöründe çalıştır. Önce [kurulum ve veri adımlarını](../README.md#kurulum-ve-veri-kontrolü)
tamamla. Aşağıdaki kontroller kayıtlı deney dosyalarını değiştirmez.
Zaman kısıtlıysa simülasyon, GA ve alt sınır kontrollerini göster.
İlk dört komut yerel veri yolunu ve dışarıda kalan oturumun kimliğini
de yazdırabilir. Sunumu kaydediyorsan ekranda yalnızca sonuç bölümünü göster.

```powershell
python run.py --check-data
python run.py --check-simulation
python run.py --check-baselines
python run.py --check-ga
python experiments.py --check-bound
```

| Kontrol | Beklenen gözlem |
|---|---|
| Veri | İlk 25 kayıttan 24'ü seçilir. Hedef 384,650 kWh. |
| Simülasyon | Bütün araçları en erken başlatmak pik gücü 105 kW'a çıkarır. Onarım sonrası pik 35 kW. |
| Baz yöntemler | FCFS 22, EDF 23 oturuma yer bulur. Eksik kalan enerji sırasıyla 85,429 ve 51,850 kWh. |
| GA | Tohum 42 ile en iyi değer 85,94904'ten 83,17566'ya iner. Bu değere 26. nesilde ulaşılır. |
| Alt sınır | 24 araç için 82,96632 birim hesaplanır. 29 araçta ayrıca kapasite çelişkisi bulunur. |

**Tek koşu ile rapor neden farklı?** Canlı gösterim ilk tohumla çalışır.
Rapor aynı problemi on ayrı başlangıçla çözer. Tohum 7, 22. nesilde
82,96632 birime ulaşır. Tohum 42 geçerli bir sonuç bulur ama aynı alt
sınıra ulaşamaz. İki değeri en iyi sonuç ve tek koşu olarak ayır.

Ham verinin kurulu olmadığı bir bilgisayarda [karşılaştırma tablosu](deneyler/karsilastirma_01_25.csv),
[yakınsama grafiği](deneyler/convergence.png) ve [problem büyüklüğü grafiği](deneyler/problem_size.png)
üzerinden aynı bulgular sunulabilir.

## Savunmada gelebilecek sorular

### 1. 214 kayıt yeterli mi?

Bu deneyde amacımız bir zaman çizelgesi üretmek. Yalnızca 24 oturumda
bile güç sınırı uygulanmadan önce yaklaşık 5,62 × 10²¹ olası plan var.
Bir hafta ve tek tesis, farklı mevsimler ve otoparklar hakkında genel
bir sonuca varmak için sınırlı. Yeni haftalarla bağımsız doğrulama gerekir.

### 2. Genetik algoritma kullanmazsak problem permütasyona dönüşür mü?

Problem, her oturum için bir başlangıç saati seçmeyi gerektiriyor.
`[2, 2, 5]` geçerli bir başlangıç dizisi olabilir. Aynı dilimi birden fazla
araç kullanabilir. İstersek araçların öncelik sırasını bir permütasyonla
kodlayıp ardından saatleri atayabiliriz. Bu, farklı bir çözüm temsilidir.

### 3. GA olmadan nasıl çözerdik?

FCFS ve EDF ile hızlıca birer plan kurduk. Küçük örneklerde tüm başlangıç
kombinasyonlarını deneyebiliriz. Başka bir seçenek, her araç ve başlangıç
çifti için bir ikili karar değişkeni tanımlayıp her araca tek başlangıç
ve her dilime en çok beş aktif araç kısıtı koymaktır. Bu son yaklaşım
gelecekte kesin çözümle karşılaştırma yapmak için kullanılabilir.

### 4. Neden ilk 25 kayıttan biri dışarıda kaldı?

Oturumun 7,725 kWh için yaklaşık 66,21 dakikaya ihtiyacı var. İlk izinli
başlangıç 02.00 UTC, ayrılış 02.43.40 UTC. Yalnızca 43,67 dakika kalıyor.
Yarım saatlik başlangıç kuralının etkisini tüm yöntemlere aynı şekilde
uyguladık. Daha kısa dilimler bu kaybı azaltabilir ve arama alanını büyütür.

### 5. Hangi kısımlar elle yazıldı?

[GA kodunda](../src/ga.py) başlangıç popülasyonu, turnuva, tek noktalı
çaprazlama, zaman kaydırma mutasyonu, elit seçimi ve nesil döngüsü var.
[Simülasyonda](../src/simulation.py) onarım, enerji, pik güç ve uygunluk
hesabı var. Python'dan yalnızca temel rastgele sayıları alıp seçim
aralıklarına kendimiz dönüştürüyoruz. Hazır GA operatörü kullanılmadı.

### 6. Son dilimde kısa süre şarj oluyorsak pik güç düşmez mi?

7 kW ile 15 dakikada 1,75 kWh aktarılır. Bu sırada araç hâlâ 7 kW çeker.
Dört aracın yarım saat, iki aracın ilk 15 dakika çalıştığı bir dilimin
ortalaması 35 kW olsa bile başlangıçtaki pik 42 kW'tır. Bu nedenle güç ve
enerji için ayrı diziler kullanıyoruz.

### 7. Geçersiz bir planın maliyeti çok düşükse turnuvayı kazanabilir mi?

Geçerli bir rakibi varsa kaybeder. Önce geçerlilik karşılaştırılır.
İki adayın durumu aynıysa enerji açığı, güç aşımı ve pencere ihlalinden
gelen cezaları da içeren düşük uygunluk değeri tercih edilir.

### 8. Onarım zaten geçerli bir plan bulduysa GA ne kazandırıyor?

Onarım sadece toplam aşımı azaltan tek araç kaydırmalarını dener.
Yerel bir çıkmazda durabilir. Maliyeti hesaba katmaz. GA yeni başlangıç
kombinasyonları üretir ve düşük maliyetli geçerli planları korur.

İlk grupta en erken başlangıçları onararak 90,52106 birimlik geçerli
bir plan elde ettik. GA'nın bulduğu en iyi plan aynı enerjiyi 82,96632
birime verdi. Bu örnekte **%8,35 düşüş**, onarılmış en erken başlangıç
planına göredir. Onarımın GA içindeki katkısını tek başına ölçmek için
ayrıca onarımlı ve onarımsız GA koşullarını karşılaştırmak gerekir.

### 9. FCFS'nin 69,01948 birimlik planı neden daha iyi sayılmıyor?

FCFS hedefin 85,429 kWh'ini veremedi. Daha az enerji aktarınca fatura da
düşebilir. İlk grupta tamamlanan oturumlar ve enerji açığı anlamlıdır.
[İkinci grupta](deneyler/karsilastirma_26_50.csv) üç yöntem de 123,949 kWh
verir ve 29,10910 birim harcar. Bu grupta maliyet tasarrufu %0'dır.

### 10. Optimumu nasıl doğruluyoruz?

Ortak güç sınırını kaldırınca her araç için en ucuz başlangıcı bağımsız
bulabiliriz. Bu maliyetleri topladığımızda hiçbir geçerli planın altına
inemeyeceği bir değer elde ederiz. 24 oturumda geçerli bir planla
82,96632 birime ulaşmak o örnek için optimumu kanıtlar.

### 11. 29 oturumda alt sınıra erişilememesi algoritmanın hatası mı?

Her aracı kendi en ucuz seçenekleriyle sınırlandır. 1 Mayıs yerel saat
09.00–16.30 arasındaki 15 dilimde her aracın bu seçenekler içindeki en
küçük işgalini bul ve topla. En az 79 araç-dilim gerekiyor. Mevcut kapasite
`15 × 5 = 75` araç-dilim. En az bir aracın daha pahalı bir başlangıca
kayması gerekir. Bulduğumuz 92,07678 birimin optimumluğu açık kalıyor.

### 12. Neden on tohum ve 110 koşu var?

Rastgele başlangıca duyarlılığı görmek için 11 koşulun her birinde aynı
10 tohumu kullandık. Her koşuda başlangıç dahil 151 ölçüm alındı.
16.610 nesil kaydı bu 110 koşuya aittir. Bir koşudaki ara nesilleri ayrı
bağımsız deneyler olarak saymıyoruz.

### 13. %10 mutasyon her durumda en iyi seçim mi?

Ana grupta alt sınıra 10/10, referans %25 ayarında 8/10,
mutasyon kapalıyken 0/10 koşuda ulaşıldı. Çaprazlama kapalıyken de
9/10 görüldü. Bulgular bu oturumlara ve tohumlara bağlı. Parametreleri
başka bir hafta üzerinde sınamak gerekir.

### 14. Uygulama büyüdükçe en çok hangi adım zorlaşır?

Onarım, aşım varsa bir araç için çok sayıda başlangıcın tüm şarj
dilimlerini tarayabilir. Standart koşuda 12.080 değerlendirme, 11.480
onarım çağrısı var. Süreyi azaltmak için önce ölçüm yapıp sık tekrarlanan
yük hesaplarına odaklanabiliriz. [Karmaşıklık hesabı](Algoritma.md#zaman-ve-bellek-karmaşıklığı)
bu maliyetleri ayrı gösteriyor.

### 15. Bu rakamlarla gerçek elektrik faturası tahmin edilebilir mi?

Tarife varsayımsal, enerji hedefi geçmişte aktarılmış `kWhDelivered`
değeridir. Gerçek talep, aracın değişken şarj gücü ve kullanıcıların
beklenmedik erken ayrılışları modellenmiyor. Sahada kullanım için bu
bilgilerle birlikte çevrimiçi yeniden planlama gerekir.
