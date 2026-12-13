# BM469 · Elektrikli araçlar için akıllı şarj planlama

Projenin amacı, araçların ayrılış saatlerine ve otoparkın güç sınırına uyarak
elektrik maliyetini düşüren bir şarj planı bulmak. Her gen, bir oturumun şarja
başlayacağı zaman dilimini gösterir. Örneğin `[2, 2, 5]` planında ilk iki araç
aynı anda şarja başlar. Her oturum için ayrı bir zaman seçtiğimizden bu bir
kısıtlı çizelgeleme problemidir.

## Sonuçlar ve proje dosyaları

İlk 25 kaydın 24'ü yarım saatlik başlangıç kuralına uydu. Genetik
algoritma (GA) bu 24 oturumun **384,650 kWh** enerji hedefini **35 kW**
sınırı içinde karşıladı. FCFS 22, EDF 23 oturumu tamamlayabildi. Sonraki
25 kayıtta ise üç yöntem de tüm hedefleri aynı maliyetle karşıladı.

| İncelemek istediğiniz konu | Dosyalar |
|---|---|
| Model, yöntem ve bulgular | [Proje raporu (PDF)](docs/BM469_Rapor.pdf) · [Düzenlenebilir rapor (Word)](docs/BM469_Rapor.docx) |
| Sunum ve canlı gösterim | [Konuşmacı notlu sunum (PowerPoint)](docs/BM469_Sunum.pptx) · [Savunma soruları ve demo](docs/Savunma.md) |
| Elle yazılan genetik algoritma | [Örnek, sözde kod ve karmaşıklık](docs/Algoritma.md) · [Operatörler](src/ga.py) · [Onarım ve değerlendirme](src/simulation.py) |
| FCFS, EDF ve GA karşılaştırması | [1–25. kayıtlar](docs/deneyler/karsilastirma_01_25.csv) · [26–50. kayıtlar](docs/deneyler/karsilastirma_26_50.csv) · [Güç ve tarife](docs/deneyler/power_and_tariff.png) |
| 110 koşunun toplu sonuçları | [Koşul özetleri](docs/deneyler/summary.csv) · [Nesillere göre ölçümler](docs/deneyler/generations.csv) · [Parametreler](docs/deneyler/parameters.png) · [Problem büyüklüğü](docs/deneyler/problem_size.png) |

![24 oturumda referans ayarı ve farklı mutasyon oranlarıyla yakınsama](docs/deneyler/convergence.png)

`docs/deneyler/` raporda kullanılan toplu sonuçları içerir. Komutları
yeniden çalıştırdığınızda yerel çıktılar `outputs/` altına yazılır.
Ham veri olmadan da raporu, grafikleri ve tabloları inceleyebilirsiniz.

## Kurulum ve veri kontrolü

Python 3.10 veya üstüyle proje dizininde bağımlılıkları kurun.

```powershell
python -m pip install -r requirements.txt
```

[ACN-Data](https://ev.caltech.edu/dataset) üzerinden Caltech tesisi için
1 Mayıs 2019 00.00 ile 8 Mayıs 2019 00.00 UTC arasındaki oturumları,
minimum enerji filtresi 0 kWh olacak şekilde JSON olarak alın.
Dosyayı `data/raw/acn_sessions.json` konumuna kaydedin veya `--data` ile
dosya yolunu belirtin. Oturum ve kullanıcı kimlikleri içerebilen ham veriler
Git dışında tutulur. Dosya eksikse program hata verir ve örnek veri üretmez.

```powershell
python run.py --check-data
python run.py --check-data --offset 25 --count 25
python run.py --check-data --count 214
python -m unittest discover -s tests -v
```

İlk üç komut sırasıyla ilk 25 oturumu, sonraki 25 oturumu ve haftanın
tamamını inceler. `--check-data` ile GA çalışmaz ve sonuç dosyası yazılmaz.
`--offset` temizlenmiş ve geliş zamanına göre sıralanmış kayıtlar üzerinde
kaç oturum atlanacağını belirtir. Her deneyde aynı aralık tekrar seçilebilir.
Test komutu, veri dosyası ve iki kayıt grubunun çıktıları hazırken 51 testi
çalıştırır. Ham veri ve sonuç dosyaları yoksa 7 test atlanır, 44 test çalışır.

## VoltPlan web arayüzü

Kayıtlı sonuçları tarayıcıda incelemek için proje dizininde çalıştırın.

```powershell
python web_ui.py
```

Panel yalnızca bu bilgisayarda [127.0.0.1:8765](http://127.0.0.1:8765/)
adresinde açılır. Terminali açık tutun. Sunucuyu durdurmak için Ctrl+C kullanın.
Bağlantı noktası doluysa `python web_ui.py --port 8766` ile başka birini seçin.

İlk kurulumda JSON verisi gereklidir. `outputs/` boşsa `python run.py` ile
ilk grubun sonuçlarını oluşturun. İkinci grup için
`python run.py --offset 25 --count 25 --output-dir outputs/26-50` komutunu
kullanın. İsteğe bağlı parametre deneyleri `python experiments.py --workers 6`
ile oluşturulur. Komut satırından yeni sonuçlar ürettikten sonra sayfayı yenileyin.

- **Genel bakış** sekmesinde güç eğrilerini ve tarifeyi inceleyin.
- **Şarj planı** sekmesinde GA, FCFS veya EDF'yi seçin. Herhangi bir oturuma
  tıklayarak bağlantı, ayrılış ve başlangıç saatlerini karşılaştırın.
- **Deneyler** sekmesinde tohum sonuçlarını ve varsa yakınsama eğrisini inceleyin.
- **Yeni simülasyon** ile seçili grupta tek bir GA koşusu başlatın. Deneme,
  kayıtlı CSV dosyalarını değiştirmez. Sonuçları saklamak için grubu
  değiştirmeden veya sayfayı yenilemeden önce
  Şarj planı ve Deneyler sekmelerinden CSV indirin.
- **Kayıtlı planın ayarlarını yükle** seçeneği, seçili grupta kaydedilen planın
  tohumunu ve GA parametrelerini forma getirir. **Çalıştır** düğmesine bastığınızda
  panel yeni planın başlangıç saatleri ile maliyetini kayıtlı planla karşılaştırır.
  Aynı veri, kod, ortam, parametreler ve tohumla aynı sonucu bekleriz.
  Geçen süre her çalıştırmada değişebilir.

`python web_ui.py --export outputs/VoltPlan.html` kayıtlı sonuçların çevrimdışı
kopyasını oluşturur. Bu dosyayı tarayıcıda açarak tablolar ve grafikler üzerinde
gezinebilirsiniz. Yeni koşu başlatmak için Python sunucusu gereklidir.

## Aşama 1 · Veri ve zaman pencereleri

- Veri yükleyici tarihi geçersiz, enerjisi sıfır veya negatif olan kayıtları eler.
  Bağlantıdan önce veya bağlantı anında biten oturumları ve tekrarlanan
  oturum kimliklerini de ayıklar.
- `kWhDelivered` deneyin enerji hedefidir. Kullanıcının gerçekte ne kadar
  şarj istediğini bu alandan çıkaramayız.
- Kayıtlar UTC olarak okunur. Tarife için tesisin yerel saati
  (`America/Los_Angeles`) kullanılır. Saat dilimi alanı yoksa UTC korunur.
- Varsayılan şarj gücü 7 kW, başlangıç aralığı 30 dakikadır.
  İlk başlangıç, bağlantı anına eşit veya ondan sonraki ilk dilim sınırıdır.
  Son başlangıç, ayrılış anından şarj süresi çıkarıldığında elde edilen
  zamana eşit veya ondan önceki son dilim sınırıdır.
- Şarj süresi saat cinsinden `hedef kWh / güç kW` olarak hesaplanır.
  Örneğin 51,85 kWh için 16.00 UTC'de başlayan şarj yaklaşık 23.24.26'da
  biter. 23.26.04'te ayrılan bu araç son dilimin bir kısmını kullanabilir.
  Ayrılışı 23.00'e yuvarlamak bu oturumu yanlışlıkla eliyordu.

| Seçim | Tek başına süreye sığan | Süreye sığmayan | Planlanacak enerji |
|---|---:|---:|---:|
| İlk 25 | 24 | 1 | 384,650 kWh |
| Sonraki 25 | 25 | 0 | 123,949 kWh |
| Haftanın tamamı | 207 | 7 | 2.044,361 kWh |

İlk 25 kayıtta süreye sığan 24 oturumun her biri için başlangıç sayısı
`son başlangıç − ilk başlangıç + 1` olur. Bu sayıları çarptığımızda yaklaşık
5,62 × 10²¹ aday plan elde ederiz. Bu hesapta ortak 35 kW sınırı henüz
uygulanmaz. Oturumların tek tek yetişmesi, hepsinin birlikte yetişeceğini
garanti etmez.

## Aşama 2 · Güç, enerji ve uygunluk hesabı

Her araç şarj sırasında 7 kW çeker. Şarjlar yalnızca dilim sınırında
başlayabildiğinden bir dilimdeki en yüksek güç, o dilimin başında şarj
olan araç sayısının 7 ile çarpımıdır. Aynı anda en çok beş araç şarj olabilir.

Örneğin dört araç 30 dakika, iki araç 15 dakika şarj olursa toplam
enerji 17,5 kWh olur. Yarım saatlik ortalama 35 kW olsa da ilk 15 dakikada
altı araç 42 kW çeker. Bu plan 35 kW sınırını ihlal eder.

`src/simulation.py` her dilim için pik gücü ve enerjiyi ayrı tutar.
Enerji, gücün saat cinsinden gerçek şarj süresiyle çarpımıdır.
Maliyet, her dilimin enerjisi ile o dilimin yerel tarifesinin çarpımlarının
toplamıdır. Varsayımsal tarife 00.00–06.00 arasında 0,12, 17.00–22.00
arasında 0,40, diğer saatlerde 0,22 birim/kWh'dir.

### Bir planı nasıl değerlendiriyoruz?

Düşük uygunluk değeri daha iyidir. Varsayılan katsayılar `config.py` içindedir.

```text
fitness = maliyet + 100 × E + 150 × G + 200 × T
```

| Terim | Hesap |
|---|---|
| E | Araçların enerji açıklarının toplamı (kWh) |
| G | Her dilimde sınırı aşan pik güç miktarlarının toplamı (kW-dilim) |
| T | Başlangıçların kendi geçerli aralıklarına toplam uzaklığı (dilim) |

Örnekteki 7 kW aşım tek bir dilimde görüldüğü için güç cezası 1.050 birimdir.
Güç cezası aşımın o dilimde kaç dakika sürdüğüne göre değişmez.
Bir planın geçerli olması için üç ihlal de sıfır olmalıdır. Ceza katsayısını
sıfırlamak kısıtı kaldırmaz. Güç aşımı olan planlarda enerji miktarı planlanan
yükü gösterir, o planın şebeke tarafından karşılanabileceği anlamına gelmez.

Onarım önce başlangıçları izin verilen aralığa çeker. Sonra yalnızca toplam
güç aşımını azaltan kaydırmaları yapar ve eşit seçenekler arasında en yakın
başlangıcı seçer. Geçerli genleri maliyeti düşürmek için değiştirmez.
Tek araç kaydırarak çözülemeyen çakışmalar kalabilir. Değerlendirme bunları
geçersiz sayar.

### Deneyi tekrar çalıştırma

```powershell
python run.py --check-simulation
python run.py
```

İlk komut GA çalıştırmadan her aracı en erken başlatan planı ve onarılmış
halini değerlendirir. İlk 25 kayıttan seçilen 24 oturum için pik güç
105 kW'tan 35 kW'a iner. Her iki planda enerji hedefi 384,65 kWh'dir.
Onarımla elde edilen geçerli planın maliyeti 90,52106 birimdir.
GA aynı enerji ve güç koşullarında 82,96632 birime ulaşarak bu plana
göre maliyeti %8,35 düşürdü.

İkinci komut FCFS, EDF ve 10 farklı rastgele başlangıçla GA'yı çalıştırır.
Karşılaştırma tablosu ve grafikler varsayılan olarak `outputs/` klasörüne yazılır.

## Aşama 3 · Genetik algoritmanın elle uygulanması

Bir kromozomdaki genlerin sırası oturumların sırasıyla aynıdır. Örneğin
`[2, 2, 5]` kromozomundaki üçüncü gen her nesilde aynı araca aittir.
Genin değeri o aracın şarja başlayacağı dilimdir.

`src/ga.py` içinde rastgele sayı kaynağı olarak `random.Random(seed)`
kullanılır. `rng.random()` ile üretilen sayılar, seçim ve kaydırma
aralıklarına kod içinde dönüştürülür. Uygunluk, kısıt denetimi ve onarım
`src/simulation.py` içindedir. GA operatörleri açık döngülerle yazılmıştır.

| Adım | Varsayılan deneyde yapılan işlem |
|---|---|
| Başlangıç | 80 plan üret, her araca geçerli bir başlangıç seç ve güç aşımını onarmayı dene. |
| Turnuva | Üç farklı birey çek. Her çekilen indeksi listenin önüne taşı ve sonraki çekilişi kalanlardan yap. En iyi bireyi ebeveyn olarak kopyala. |
| Tek noktalı çaprazlama | %85 olasılıkla iki gen arasından bir kesim noktası seç. Bu noktadan sonraki genleri ebeveynler arasında değiştirerek iki çocuk oluştur. |
| Zaman kaydırma mutasyonu | Her gen için %25 olasılıkla en fazla üç dilim ileri veya geri kaydır. Aynı konumu ve park penceresi dışındaki seçenekleri çıkar. Tek seçenekli genleri koru. |
| Elitizm | Her seferinde daha önce seçilmeyen en iyi bireyi bul. Dört bireyi değiştirmeden yeni nesle kopyala. |
| Yeni nesil | Elitlerden sonra boş kalan 76 yeri onarılmış çocuklarla doldur. Toplam 150 nesil üret. |

İki aday karşılaştırılırken önce geçerli olan kazanır. Geçerlilikleri
aynıysa daha düşük fitness tercih edilir. Eşitlikte ilk incelenen aday
korunur. Çok düşük ceza katsayılarıyla ilk geçerli plan bulunduğunda
sayısal fitness artabilir. Bu nedenle geçerlilik de ayrıca kaydedilir.

### Gelişimi izleme

```powershell
python run.py --check-ga
python run.py
python -m unittest discover -s tests -v
```

İlk komut `config.py` içindeki ilk tohumla bir kez çalışır. Başlangıç
popülasyonu 0. nesildir. Ardından o ana kadarki en iyi planın değiştiği
nesiller yazdırılır. Bu komut mevcut deney dosyalarını değiştirmez.

İkinci komut bütün tohumlarla çalışır. `outputs/ga_runs.csv` dosyasında
her koşunun başlangıç değeri, en iyi planın ilk bulunduğu nesil, son
maliyet, ihlaller, geçerlilik ve süre bulunur. `outputs/ga_convergence.png`
başlangıçtan son nesle kadar izlenen en iyi fitness değerlerini gösterir.
Aynı kod, veri, ayarlar ve tohumla plan tekrarlanabilir. Çalışma süresi
bilgisayarın yüküne göre değişir.

## Aşama 4 · FCFS, EDF ve GA karşılaştırması

Üç yöntem de çevrimdışı çalışır. Aynı oturumları, yarım saatlik başlangıç
dilimlerini, 7 kW sabit şarj gücünü, yerel tarifeyi ve 35 kW sınırını kullanır.
Öncelik sıraları `src/baselines.py` içinde ekleme sıralamasıyla oluşturulur.

- **FCFS** ilk bağlanan araca öncelik verir. Aynı anda bağlanan araçlarda
  oturum kimliği sırayı belirler.
- **EDF** ilk ayrılacak araca öncelik verir. Eşitlikte önce bağlantı zamanı,
  sonra oturum kimliği kullanılır. Araçlar henüz gelmeden ileriye dönük yer
  ayrılabilir. Şarj bağlantıdan sonra başlar.

İki yöntem de önceki atamaları korur ve her araç için kesintisiz şarjın
sığdığı en erken başlangıcı seçer. Uygun aralık bulunamazsa araca başlangıç
atanmaz ve sıradaki araca geçilir. O aracın hedefi enerji açığına eklenir.
İlk aşamada bireysel süre kontrolünü geçemeyen oturumlar ise tüm yöntemler
için en başta ayrılır.

Bu kural, yeri olmayan aracı dolu bir aralığa zorla eklerken oluşan güç
aşımını önler. Güç sınırına uyup bazı araçları şarj edemeyen bir plan
enerji hedefini kaçırdığı için geçersizdir. Böyle bir durumda yöntemleri
tamamlanan oturum sayısı ve enerji açığıyla karşılaştırırız. Tasarruf yüzdesi
yalnızca aynı grupta tüm hedefleri karşılayan iki geçerli plan için hesaplanır.

### İki ardışık grubu tekrar çalıştırma

```powershell
python run.py --check-baselines
python run.py
python run.py --offset 25 --count 25 --output-dir outputs/26-50
```

İlk komut GA çalıştırmadan FCFS ve EDF sonuçlarını ve atanamayan
oturumları gösterir. Sonraki iki komut sonuçları ayrı klasörlere yazar.
`comparison_summary.csv` yöntemleri, `session_plans.csv` aynı oturum için
seçilen başlangıç dilimlerini gösterir. Oturum numarası, seçilen grubun
zaman kontrolünden geçen kayıtları içindeki sıradır. Dilim 0 geçerli bir
başlangıçtır. Boş kalan oturumlar “Atanamadı” olarak gösterilir.

| Kayıtlar | Yöntem | Tamamlanan | Enerji açığı (kWh) | Pik (kW) | Tam hizmet maliyeti |
|---|---|---:|---:|---:|---:|
| 1–25 | FCFS | 22/24 | 85,429 | 35 | — |
| 1–25 | EDF | 23/24 | 51,850 | 35 | — |
| 1–25 | GA (seed 7) | 24/24 | 0 | 35 | 82,96632 |
| 26–50 | FCFS | 25/25 | 0 | 35 | 29,10910 |
| 26–50 | EDF | 25/25 | 0 | 35 | 29,10910 |
| 26–50 | GA (seed 42) | 25/25 | 0 | 28 | 29,10910 |

İlk gruptaki 51,85 kWh hedefli araç yalnızca 30. dilimde başlayabilir.
İki öncelik kuralı da daha önce yerleştirdiği araçlar nedeniyle bu aracı
planlayamaz. GA başlangıçları birlikte değiştirerek tüm hedefleri karşılar.
İkinci grupta maliyetler eşittir. Tablodaki GA pik gücü seçilen tek koşuya aittir.

### En iyi maliyeti doğrulama

Ortak güç sınırını geçici olarak kaldırıp her araç için izin verilen
başlangıçları tek tek deneriz. Her aracın en düşük maliyetini topladığımızda
tam hizmet için bir alt sınır buluruz. Ortak kısıtı geri eklemek seçenekleri
azaltabileceğinden bu toplamın altına inilemez. Alt sınıra ulaşan geçerli
bir plan, o grup ve bu model için en düşük maliyetli plandır.

Bu kontrol GA'ya çözüm sağlamaz. İlk grupta 10 GA koşusunun 8'i 82,96632
birime, ikinci grupta 10 koşunun tamamı 29,10910 birime ulaştı. Başka
gruplarda araçların en ucuz dilimleri çakışabilir ve alt sınır erişilemez olabilir.

## Aşama 5 · Parametre deneyleri ve performans

`experiments.py` her koşulda `config.py` içindeki aynı 10 tohumu kullanır.
Ana grup ilk 25 kayıttan planlanabilen 24 oturumdur. Referans ayar
80 birey, gen başına %25 mutasyon, %85 çaprazlama, 4 elit ve 150 nesildir.
Her deneyde tek bir alanı değiştirdik. Referans koşularını tekrar saymadan
11 koşulda toplam 110 plan ürettik. Bu tasarım parametreler arası etkileşimleri ölçmez.

```powershell
python experiments.py --workers 6
python experiments.py --report-only
python experiments.py --check-bound
```

İlk komut bağımsız koşuları altı işlemde yürütür ve raporları üretir.
İkinci komut kaydedilen verilerden raporları tekrar oluşturur. Üçüncü
komut GA'yı çalıştırmadan her grubun en ucuz başlangıç saatlerini denetler.
Deneyler için ayrı sonuç klasörü seçmek isterseniz `--output-dir` kullanın.

### 24 oturumda parametrelerin etkisi

110 koşunun tümünde enerji hedefi karşılandı ve pik güç 35 kW oldu.
Tabloda sadece 24 oturumlu ana grubun 90 koşusu yer alır. Alt sınır
82,96632 birimdir. Geçerli bir plan bu maliyete ulaştığında o grup için
optimum olduğu doğrulanır.

| Referansa göre değişiklik | Ortalama maliyet | Örnek std. sapma | Alt sınıra erişim | Ortalama CPU (sn) |
|---|---:|---:|---:|---:|
| Referans | 83,00819 | 0,08827 | 8/10 | 10,60 |
| 40 birey | 83,00656 | 0,08493 | 8/10 | 5,18 |
| 120 birey | 82,98725 | 0,06620 | 9/10 | 16,26 |
| Mutasyon kapalı | 84,43857 | 0,52462 | 0/10 | 5,92 |
| %10 mutasyon | 82,96632 | 0,00000 | 10/10 | 9,10 |
| %40 mutasyon | 83,04322 | 0,18192 | 8/10 | 11,87 |
| Çaprazlama kapalı | 82,98725 | 0,06620 | 9/10 | 10,81 |
| %65 çaprazlama | 82,98725 | 0,06620 | 9/10 | 10,68 |
| %100 çaprazlama | 83,00819 | 0,08827 | 8/10 | 10,71 |

%10 mutasyon ana grupta denenen ayarlar içinde en düşük ortalama maliyeti
verdi. Mutasyon kapatıldığında hiçbir koşu alt sınıra ulaşamadı.
Çaprazlamayı kapatmak ise bu grupta belirgin bir kayıp yaratmadı.
10 tohum ve tek gruptaki sonuçlar bütün otopark senaryolarına genellenemez.
Tekrarlanabilirlik için `config.py` içindeki referans ayarları koruduk.

### Nesil bütçesi

Başlangıç popülasyonu 0. nesildir. Her koşunun 151 ölçümünden 0, 10, 25,
50, 75, 100 ve 150. nesillerdeki sonuçları aldık. Bu ölçümler aynı koşunun
ara değerleridir. Her nesilde tüm bireyler değerlendirilir. Değerlendirme
sayısı `popülasyon × (nesil + 1)` olduğu için 150 nesilde 40, 80 ve 120
birey sırasıyla 6.040, 12.080 ve 18.120 değerlendirme gerektirir.

| Nesil | Referans ortalama maliyet | Referansta alt sınıra erişim | %10 mutasyonda erişim |
|---:|---:|---:|---:|
| 0 | 86,87456 | 0/10 | 0/10 |
| 25 | 83,18825 | 4/10 | 7/10 |
| 50 | 83,07099 | 5/10 | 8/10 |
| 75 | 83,00819 | 8/10 | 8/10 |
| 100 | 83,00819 | 8/10 | 8/10 |
| 150 | 83,00819 | 8/10 | 10/10 |

Referans ayarda 75. nesilden sonra ek kazanç görülmedi. %10 mutasyonda
iki koşu alt sınıra ancak 119. ve 135. nesillerde ulaştı. Bu yüzden 75
nesli tüm ayarlar için yeterli kabul edemeyiz.

### Problem büyüklüğü ve alt sınır

İlk 21, 25 ve 30 kaydın sırasıyla 20, 24 ve 29 tanesi tek başına
planlanabildi. Bu üç grup iç içedir. Oturum sayısıyla birlikte enerji
talebi ve park pencereleri de değişir.

| Oturum | Hedef (kWh) | Bağımsız alt sınır | Ortalama maliyet | Alt sınıra erişim | Geçerli |
|---:|---:|---:|---:|---:|---:|
| 20 | 312,553 | 67,10498 | 67,10498 | 10/10 | 10/10 |
| 24 | 384,650 | 82,96632 | 83,00819 | 8/10 | 10/10 |
| 29 | 410,735 | 88,70502 | 92,22004 | 0/10 | 10/10 |

29 oturumda bağımsız alt sınıra ulaşmak mümkün değildir. Her araç için
en ucuz başlangıçların tamamını ele aldık. Her aracın, bu seçenekler
arasında 1 Mayıs yerel saat 09.00–16.30 aralığında işgal edeceği en az
dilim sayısını bulup topladık. En az 79 araç-dilim gerekir. Oysa 15 dilimde
aynı anda 5 araç için yalnızca 75 araç-dilim vardır. Kısa son dilimlerde de
dilim başında tam güç çekilir. Bu yüzden tüm araçlar aynı anda en ucuz
seçeneklerini kullanamaz. En iyi bulunan 92,07678 birimin küresel optimum
olup olmadığı bu deneyle belirlenemedi.

### Çıktılar ve hesaplama kuralları

`outputs/experiments/` altında oluşan dosyalar Git dışında tutulur.

| Dosya | İçerik |
|---|---|
| `settings.json` | Veri dosyasının SHA-256 özeti, Python sürümü, ayarlar ve işçi sayısı |
| `runs.csv` | 110 koşunun tohumları, ayarları, son planları ve ölçümleri |
| `history.csv` | Tüm koşuların 16.610 nesil kaydı |
| `summary.csv` | Koşul başına ortalama, standart sapma, en iyi ve en kötü maliyet ile başarı oranları |
| `generations.csv` | Seçilen ara nesillerdeki istatistikler |
| `parameters.png`, `convergence.png`, `problem_size.png` | Parametreler, yakınsama ve grup büyüklüğüne göre grafikler |

Maliyet istatistiklerinde yalnızca geçerli planlar kullanılır. Örnek
standart sapması için payda n−1'dir. Geçerli plan yoksa maliyet istatistikleri
boş kalır. Başarı oranlarında payda tüm koşulardır. `median_first_hit`
yalnızca alt sınıra erişenlerin ilk erişim neslinin ortancasıdır.
`mean_gap_pct`, geçerli planların ortalama maliyetinin bağımsız alt sınırı
yüzde kaç aştığını gösterir. Bu fark her zaman gerçek optimuma uzaklığı vermez.
GA içindeki işlemci süresi (`cpu_s`) ve geçen süre (`elapsed_s`) ayrı ölçülür.
Süreler bilgisayarın yüküne ve eş zamanlı işlem sayısına bağlıdır.

## Veri kaynağı

Lee, Z. J., Li, T. ve Low, S. H. (2019).
[ACN-Data: Analysis and Applications of an Open EV Charging Dataset](https://doi.org/10.1145/3307772.3328313).
*Proceedings of the Tenth ACM International Conference on Future Energy Systems*, 139–149.
