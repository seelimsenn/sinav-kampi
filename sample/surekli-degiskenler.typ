// Sample lecture note written for this project. Build with: uv run python sample/build.py
//
// Formulas are written in backticks and set on one line in the text face.

#let accent = rgb("#1f5a57")
#let muted = rgb("#5c6362")
#let hairline = 0.5pt + rgb("#b9c2c0")

#set document(
  title: "Sürekli Rastgele Değişkenler",
  author: "Sınav kampı",
  description: "Sürekli dağılımlara giriş için özgün ders notu. CC BY 4.0.",
  date: datetime(year: 2026, month: 12, day: 26),
)
#set page(
  paper: "a4",
  margin: (x: 31mm, top: 24mm, bottom: 23mm),
  footer: context align(center, text(size: 9.5pt, fill: muted, counter(page).display())),
)
#set text(
  font: "Libertinus Serif",
  size: 11.5pt,
  lang: "tr",
  hyphenate: false,
  ligatures: false,
  fallback: false,
)
#set par(leading: 0.68em, spacing: 1.2em, justify: false)
#set smartquote(enabled: false)
#set enum(indent: 0.4em, body-indent: 0.7em, spacing: 1em)
#set list(indent: 0.4em, body-indent: 0.7em, spacing: 0.85em, marker: text(fill: accent)[•])

#set heading(numbering: "1")
#show heading.where(level: 2): set heading(numbering: none)
#show heading.where(level: 1): it => block(above: 2.1em, below: 1em, sticky: true, {
  set text(size: 15.5pt, weight: 600)
  text(fill: accent, counter(heading).display())
  h(0.6em)
  it.body
})
#show heading.where(level: 2): it => block(above: 1.55em, below: 0.8em, sticky: true, {
  set text(size: 12pt, weight: 600)
  it.body
})

// Single letters are variables (italic); longer names and words stay upright. Lines may
// break before = or ≈, and before + or − in long sums, but never inside parentheses.
#let formula(source) = {
  show regex("[A-Za-zμσ]+"): it => if it.text.clusters().len() == 1 { emph(it) + h(0.045em) } else { it }
  let split-before(signs, text) = {
    let (pieces, depth) = (("",), 0)
    for word in text.split(" ") {
      if depth == 0 and word in signs { pieces.push(word) } else {
        pieces.last() += if pieces.last() == "" { word } else { " " + word }
      }
      depth += word.matches(regex("[({]")).len() - word.matches(regex("[)}]")).len()
    }
    pieces
  }
  let pieces = split-before(("=", "≈"), source)
  pieces = pieces.map(piece => if piece.clusters().len() > 30 { split-before(("+", "−"), piece) } else { piece })
  pieces.flatten().map(box).join(" ")
}
// The default raw style shrinks text to 0.8em; 1.25em undoes it.
#show raw: set text(font: "Libertinus Serif", size: 1.25em)
#show raw.where(block: false): it => formula(it.text)
#show raw.where(block: true): it => block(inset: (left: 2em), above: 1.1em, below: 1.2em, formula(it.text))

// Definitions, rules and examples stay on one page, so a quote never runs over a page break.
#let tanim(term, body) = block(above: 1.35em, below: 1.35em, breakable: false, {
  text(weight: 600, fill: accent)[Tanım (#term).]
  [ ]
  body
})
#let ornek(number, title, body) = block(above: 1.4em, below: 1.4em, inset: (left: 1.6em), breakable: false, {
  text(weight: 600)[Örnek #number (#title).]
  [ ]
  body
})
#let kural(title, body) = block(above: 1.2em, below: 1.2em, breakable: false, {
  text(weight: 600)[#title.]
  [ ]
  body
})

// The second sample note, kept for the final measurement: see evaluation/criteria.md.

#text(size: 20pt, weight: 600)[Sürekli Rastgele Değişkenler]
#v(-0.6em)
#text(fill: muted)[Sürekli dağılımlara giriş için ders notu]
#line(length: 100%, stroke: hairline)

Sayarak değil ölçerek bulunan büyüklükler vardır: bir bekleme süresi, bir kavanozun ağırlığı,
bir boruda ölçülen sıcaklık. Bu not, böyle büyüklükler için olasılığın nasıl hesaplandığını
anlatır. Ondalık sayılarda virgül, yaklaşık değerlerde `≈` işareti kullanıyoruz.

= Sürekli rastgele değişken

Bir rastgele değişken bir aralıktaki her gerçek sayıyı değer olarak alabiliyorsa ona sürekli
rastgele değişken denir. Arı kovanının iç sıcaklığı 34 ile 36 derece arasında herhangi bir sayı
olabilir; iki ölçüm arasında her zaman bir üçüncüsü düşünülebilir.

#tanim("sürekli rastgele değişken")[Olasılığı bir `f` fonksiyonunun altında kalan alanla verilen
rastgele değişkene sürekli rastgele değişken, `f` fonksiyonuna da olasılık yoğunluk fonksiyonu
denir.]

Sürekli bir değişkenin tek bir değeri tam olarak alma olasılığı sıfırdır, çünkü tek bir noktanın
üstünde alan yoktur. Bu yüzden `P(X < a)` ile `P(X ≤ a)` aynı sayıdır.

= Olasılık yoğunluk fonksiyonu

#kural("Yoğunluk fonksiyonunun iki koşulu")[Bir `f` fonksiyonunun yoğunluk olabilmesi için hiçbir
yerde negatif olmaması ve altındaki toplam alanın 1 olması gerekir.]

`P(a < X < b)` olasılığı, `f` grafiğinin `a` ile `b` arasında kalan alanıdır:

```
P(a < X < b) = ∫ f(x) dx   (sınırlar a ve b)
```

Yoğunluğun kendisi bir olasılık değildir. `f(x)` değeri 1'den büyük olabilir; olasılık olan,
aralık üzerindeki alandır.

#ornek(1, "baskı süresi")[Bir baskı atölyesinde bir afişin baskısı en çok 4 dakika sürüyor.
Sürenin yoğunluğu 0 ile 4 arasında `f(x) = x / 8`, bunun dışında 0'dır. Toplam alan
`4 · 0,5 / 2 = 1` olduğu için bu bir yoğunluktur. Baskının 2 dakikadan kısa sürme olasılığı
`P(X < 2) = 2 · 0,25 / 2 = 0,25` bulunur.]

= Birikimli dağılım fonksiyonu

#tanim("birikimli dağılım fonksiyonu")[`F(x) = P(X ≤ x)` fonksiyonuna birikimli dağılım
fonksiyonu denir.]

`F` hiç azalmaz; çok küçük değerlerde 0'a, çok büyük değerlerde 1'e yaklaşır. İki sınır
arasındaki olasılık, `F` değerlerinin farkıdır:

```
P(a < X ≤ b) = F(b) − F(a)
```

#ornek(2, "baskı süresi, aralık")[Örnek 1'deki afiş için 0 ile 4 arasında `F(x) = x^2 / 16` olur.
Baskının 1 ile 3 dakika arasında sürme olasılığı `F(3) − F(1) = 9/16 − 1/16 = 0,5` bulunur.]

= Beklenen değer ve varyans

Sürekli bir değişkende beklenen değer, her değerin yoğunlukla ağırlıklandırılıp toplanmasıdır;
toplamın yerini integral alır.

```
E[X] = ∫ x · f(x) dx
```
```
Var(X) = E[X^2] − (E[X])^2
```

Beklenen değer dağılımın ağırlık merkezidir. Varyans ise değerlerin bu merkezden ne kadar
uzağa yayıldığını ölçer ve birimi, ölçülen büyüklüğün biriminin karesidir. Standart sapma
varyansın kareköküdür.

#ornek(3, "ortalama baskı süresi")[Örnek 1'deki yoğunluk için `E[X] = 64 / 24 ≈ 2,667` dakika,
`E[X^2] = 256 / 32 = 8` olur. Varyans `8 − (8/3)^2 = 8/9 ≈ 0,889` bulunur.]

= Düzgün dağılım

#tanim("düzgün dağılım")[`a` ile `b` arasındaki her eşit uzunluktaki aralığın olasılığı aynıysa
`X` değişkeni `[a, b]` üzerinde düzgün dağılımlıdır.]

Yoğunluk bu aralıkta sabittir ve alanın 1 olması için yüksekliği `1 / (b − a)` olmalıdır.

```
f(x) = 1 / (b − a)
```
```
E[X] = (a + b) / 2
```
```
Var(X) = (b − a)^2 / 12
```

#ornek(4, "tramvay bekleme")[Bir durağa tramvay 12 dakikada bir geliyor ve yolcu durağa rastgele
bir anda varıyor. Bekleme süresi 0 ile 12 arasında düzgün dağılımlıdır. 9 dakikadan uzun
bekleme olasılığı `(12 − 9) / 12 = 0,25` olur. Beklenen bekleme süresi `(0 + 12) / 2 = 6`
dakika, varyans `12^2 / 12 = 12` bulunur.]

= Üstel dağılım

Üstel dağılım, sıradaki olayı ne kadar bekleyeceğimizi anlatmak için kullanılır: bir
danışma masasına gelecek sonraki telefon ya da bir sensörün vereceği sonraki uyarı gibi.
Parametresi `λ`, birim zamanda ortalama kaç olay olduğunu söyler; iki olay arasındaki ortalama
süre `1 / λ` olur.

```
f(x) = λ · e^(−λx)   (x ≥ 0)
```
```
P(X > x) = e^(−λx)
```
```
E[X] = 1 / λ
```
```
Var(X) = 1 / λ^2
```

#kural("Hafızasızlık")[Üstel dağılımda o ana kadar beklemiş olmak kalan sürenin dağılımını
değiştirmez: `P(X > s + t | X > s) = P(X > t)`.]

#ornek(5, "danışma masası")[Bir danışma masasında iki telefon arasındaki süre ortalaması 5 dakika
olan üstel dağılıma uyuyor, yani `λ = 1/5 = 0,2`. Sonraki telefonun 10 dakikadan geç gelme
olasılığı `e^(−2) ≈ 0,135` olur. 3 ile 8 dakika arasında gelme olasılığı
`e^(−0,6) − e^(−1,6) ≈ 0,347` bulunur.]

= Normal dağılım ve standartlaştırma

Birçok ölçüm, ortalamanın çevresinde toplanır ve iki yana doğru seyrekleşir. Normal dağılım bu
çan biçimini iki sayıyla anlatır: ortalama `μ` ve standart sapma `σ`. Eğri `μ` çevresinde
simetriktir; `σ` büyüdükçe yayvanlaşır.

#kural("Standartlaştırma")[`Z = (X − μ) / σ` değişkeni, ortalaması 0 ve standart sapması 1 olan
standart normal dağılıma uyar. Standart normalin birikimli değeri `Φ(z)` ile gösterilir.]

Simetri yüzünden `Φ(−z) = 1 − Φ(z)` olur. Bu notta şu tablo değerleri kullanılır:
`Φ(0,5) = 0,6915`, `Φ(1) = 0,8413`, `Φ(1,5) = 0,9332`, `Φ(2) = 0,9772`.

#ornek(6, "reçel kavanozu")[Kavanozlara konan reçelin ağırlığı ortalaması 370 gram, standart
sapması 4 gram olan normal dağılıma uyuyor. Bir kavanozun 364 gramdan hafif olması için
`z = (364 − 370) / 4 = −1,5` bulunur ve olasılık `1 − 0,9332 = 0,0668` olur. 366 ile 374 gram
arasında olma olasılığı `Φ(1) − Φ(−1) = 2 · 0,8413 − 1 = 0,6826` bulunur.]

= Sık yapılan hatalar

- *Yoğunluğu olasılık sanmak.* `f(2)` değeri `P(X = 2)` demek değildir; sürekli değişkende tek
  noktanın olasılığı sıfırdır.
- *`λ` ile ortalamayı karıştırmak.* Ortalama süre 5 dakikaysa `λ = 5` değil `λ = 0,2` olur.
- *Standartlaştırırken varyansa bölmek.* Paydaya `σ^2` değil `σ` yazılır.
- *Simetriyi unutmak.* `Φ(−1,5)` değeri `Φ(1,5)` ile aynı değildir; 1'den çıkarılır.

== Kendine sor

Bir değişken 0 ile 10 arasında düzgün dağılımlıysa 7'den küçük olma olasılığı nedir? Ortalaması
2 saat olan üstel bir sürenin 4 saati aşma olasılığı nasıl yazılır?
