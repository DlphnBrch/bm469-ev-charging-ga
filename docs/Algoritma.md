# Şarj planı nasıl üretiliyor?

[Proje özeti](../README.md) · [GA operatörleri](../src/ga.py) · [Simülasyon ve onarım](../src/simulation.py) · [Savunma notları](Savunma.md)

## Tek bir geni okuyalım

Zaman çizelgesi 08.00'de başlasın. Bir araç 08.10'da bağlanıp 10.20'de
ayrılıyor ve 7 kWh enerji istiyor. 7 kW güçle tam bir saat gerekir.
Başlangıçlar yarım saat aralıklı olduğu için 08.30 veya 09.00 seçilebilir.
Bu aracın geni 1 veya 2 değerini alır. Saat 09.30'da başlarsa şarjı
10.30'da biter ve ayrılış saatini kaçırır.

Genel durumda zamanları başlangıç noktasına göre saat cinsinden ifade edelim.
`Δ` dilim süresi, `p` şarj gücü, `eᵢ` enerji hedefi olsun.

```text
Aᵢ = yukarı_yuvarla(bağlantıᵢ / Δ)
Lᵢ = aşağı_yuvarla((ayrılışᵢ − eᵢ / p) / Δ)
dᵢ = yukarı_yuvarla(eᵢ / (p × Δ))
```

`Aᵢ > Lᵢ` ise araç bu modelde tek başına dahi zamanında tamamlanamaz.
Bu kayıt karşılaştırma öncesinde ayrılır. Kalan her araç için
`Aᵢ ≤ xᵢ ≤ Lᵢ` koşulunu sağlayan bir tam sayı seçilir. Güç kısıtını
uygulamadan önce aday sayısı `∏ᵢ (Lᵢ − Aᵢ + 1)` olur. Birden fazla
aracın aynı başlangıç dilimini seçebilmesi bu çarpımı açıklar.

## İki ebeveynden yeni plan üretimi

Bu bölümdeki dört araç ve seçilen rastgele değerler öğretim amaçlıdır.
Her sütun aynı araca ait kalır. Kesim noktası ikinci genin sonudur.

| İşlem | Araç 1 | Araç 2 | Araç 3 | Araç 4 |
|---|---:|---:|---:|---:|
| İzin verilen başlangıçlar | 1–2 | 0–3 | 2–5 | 4 |
| Ebeveyn A | 1 | 1 | 5 | 4 |
| Ebeveyn B | 2 | 0 | 2 | 4 |
| Çocuk 1 | 1 | 1 | 2 | 4 |
| Çocuk 2 | 2 | 0 | 5 | 4 |
| Çocuk 1, üçüncü genin mutasyonu sonrası | 1 | 1 | 3 | 4 |

Çocuk 1'in üçüncü geni 2'den en çok üç dilim uzaklaşabilir.
Aracın penceresiyle kesiştirip mevcut değeri çıkarınca geriye
3, 4 ve 5 kalır. Örnekte 3 çekildi. Dördüncü genin tek olası
değeri 4 olduğu için mutasyon bu geni değiştiremez.

## Bir koşunun sözde kodu

`N` oturum sayısını gösterir. `P` popülasyon büyüklüğü, `B` üretilecek
yeni nesil sayısı, `L` elit sayısı ve `K` turnuvadaki aday sayısıdır.
Bu dört ayarın varsayılanları sırasıyla 80, 150, 4 ve 3'tür.
Rastgeleliğin kaynağı `random.Random(seed).random()`
ile üretilen `0 ≤ u < 1` sayısıdır. Kapalı bir tam sayı aralığında
çekiliş için `a + aşağı_yuvarla(u × (b − a + 1))` hesaplanır.

```text
P kez tekrarla
    her araç için [Aᵢ, Lᵢ] içinden bir başlangıç çek
    planı onar ve popülasyona ekle

nesil = 0, …, B için
    popülasyondaki her planı değerlendir
    en iyi adayı bul ve şimdiye kadarki en iyiyle karşılaştır
    iyileşme varsa planın kopyasını ve nesil numarasını sakla
    en iyi maliyeti, uygunluğu, geçerliliği ve süreleri kaydet
    son nesle gelindiğinde döngüden çık

    yeni popülasyonu boş oluştur
    L kez en iyi seçilmemiş bireyi tara, işaretle ve kopyala
    yeni popülasyonda yer olduğu sürece
        iki bağımsız turnuvadan birer ebeveyn seç
        en az iki gen varsa ve yeni çekilen u < 0,85 ise
            1 ile N − 1 arasında kesim noktası çek
            ebeveynlerin kesimden sonraki bölümlerini değiştir
        aksi durumda iki ebeveyni kopyala
        yer kaldığı sürece sıradaki çocuk için
            her gen için yeni bir u çek
            u < 0,25 ise izinli aralıkta en fazla üç dilim kaydır
            farklı bir değer yoksa mevcut geni koru
            çocuğu onar ve yeni popülasyona ekle
    eski popülasyonun yerine yeni popülasyonu geçir

en iyi planı, ilk bulunduğu nesli ve geçmişini döndür
```

**Turnuva.** Her turnuvada `0, …, P−1` indeksleri yeniden oluşturulur.
`j = 0, …, K−1` adımlarında `[j, P−1]` aralığından bir konum çekilir.
Bu konum ile `j` konumundaki indeksler yer değiştirir. Böylece tek
turnuvada aynı birey iki kez seçilemez. Ayrı turnuvaların kazananı aynı olabilir.

**Karşılaştırma.** Geçerli plan önceliklidir. İki planın geçerliliği aynıysa
daha düşük uygunluk değeri kazanır. Sayısal tolerans içinde eşitlikte
önce incelenen korunur. Uygunluk değeri `C + 100E + 150G + 200T` şeklindedir.
`C` tarife maliyeti, `E` toplam eksik kWh, `G` dilimlerdeki güç aşımlarının
toplamı, `T` başlangıçların izinli pencerelerden toplam uzaklığıdır.

## Çakışma onarımı

Altı araç aynı dilimde şarj olursa güç 42 kW'a çıkar. Bunlardan biri
komşu dilime taşınabiliyorsa ve bu hamle toplam aşımı azaltıyorsa
onarım o seçeneği değerlendirebilir. Bir aracın şarjı birkaç dilim
sürüyor olabilir. Bu yüzden her adayın tüm süresi kontrol edilir.

```text
her başlangıcı kendi penceresinin içine çek ve yük profilini oluştur
tekrarla
    değişiklik = hayır
    her araç için
        başlangıç sabitse veya araç aşım olan bir dilime değmiyorsa atla
        aracın yükünü geçici olarak çıkar
        en iyi seçenek olarak eski başlangıcı al
        her izinli başlangıçta aracı eklemenin toplam aşıma katkısını hesapla
        en az katkıyı veren, eşitlikte eski başlangıca en yakın seçeneği al
        yükü seçilen başlangıçta geri ekle
        başlangıç değiştiyse geni güncelle ve değişiklik = evet yap
değişiklik olmayan ilk tam taramadan sonra planı döndür
```

Bu aşama tarifeyi kullanmaz. Eski konum eşitlikte en yakın seçenek olduğu
için her gerçek kaydırma toplam aşımı kesin olarak azaltır. Sonlu sayıda
plan vardır ve onarım durur. İki aracı birlikte taşımayı gerektiren bir
çakışma kalabilir. Bu yüzden sonucun geçerliliğini simülasyon ayrıca denetler.

## Zaman ve bellek karmaşıklığı

`N` oturum, `H` toplam zaman dilimi, `D` bir aracın kapladığı en fazla
dilim, `W` bir aracın sahip olduğu en fazla başlangıç seçeneği olsun.
`R` onarımda yapılan tam tarama sayısıdır. Her çağrıda değişebilir.

| İşlem | Süre üst sınırı | Gerekçe |
|---|---|---|
| Bir planın değerlendirilmesi | `O(H + ND)` | Enerji ve güç dizileri üzerinde gezilir. |
| Bir turnuva | `O(P + K + N)` | İndeks dizisi kurulur, K aday çekilir ve kazanan kopyalanır. |
| Çaprazlama ve mutasyon | `O(N)` | Genler sabit sayıda taranır. |
| Elitlerin kopyalanması | `O(P + L(P + N))` | İşaret dizisi kurulur ve her elit için bir tarama yapılır. |
| Bir onarım | `O(H + ND + RNWD)` | Her turda en çok N araç için W başlangıç, başlangıç başına D dilim kontrol edilir. |
| FCFS veya EDF | `O(N² + H + NWD)` | Ekleme sıralamasından sonra ilk uygun aralık aranır. |

Varsayılan 7 ve 35 kW ile her başarılı kaydırma toplam aşımı en az
bir **7 kW-dilim** azaltır. Başlangıçta aşım en çok `ND` adet böyle
birimdir. Son değişikliksiz turla birlikte `R ≤ ND + 1` kaba bir üst
sınırdır. Tüm başlangıçlar zaten uygunsa tek tarama yeterlidir.

Bir değerlendirme süresini `V`, bir onarımın üst sınırını `Q` ile gösterirsek
bir GA koşusunun süre üst sınırı aşağıdaki gibi yazılabilir.

```text
O( P(N + Q) + (B + 1)PV
   + B[P + L(P + N) + (P − L)(P + K + N + Q)] )
```

Başlangıç nesli de değerlendirildiği için bir referans koşusunda
`80 × 151 = 12.080` değerlendirme yapılır. Elitler yeniden onarılmaz.
Onarım çağrısı sayısı `80 + 150 × 76 = 11.480` olur.
Her bireyin yük ve enerji profili tutulduğu için tek koşunun çalışma
belleği `O(P(N + H) + B)` düzeyindedir. Paralel koşuların bellek
gereksinimleri buna eklenir.
