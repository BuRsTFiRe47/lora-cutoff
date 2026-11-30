# LoRA Cutoff

**[Türkçe](#türkçe) · [English](#english)**

<p align="center">
  <img src="docs/screenshot-dark.png" alt="LoRA Cutoff" width="760">
</p>

---

## Türkçe

LoRA klasörün çok mu şişti? **LoRA Cutoff**, seçtiğin tarihten *önceki* LoRA'ları tek tıkla devre dışı bırakır; reForge / A1111 / Forge'da LoRA listesinde sadece güncel olanlar görünür. İşin bitince **Hepsini Aç** ile her şey eski haline döner. Hiçbir dosya silinmez, taşınmaz, içeriğine dokunulmaz.

### Özellikler

- **İki sekme:** *Tarihe göre* (kesim tarihinden eskileri kapat) ve *Elle seç* (tarihten bağımsız, istediğin klasörü/LoRA'ları kapat veya aç)
- Tek tık: **Eskileri Devre Dışı Bırak** (onay penceresi isteğe bağlı)
- Alt klasörler dahil (kapatılabilir)
- **İstisna listesi:** dosya/klasör adı, göreli yol veya `*` / `?` desenleri (ör. `Favoriler`, `*pony*`, `Karakterler/Yeni`). Eşleşenler hiçbir zaman kapatılmaz; klasör eşleşirse içindekilerin hepsi korunur
- **Elle seç:** bir klasörün tamamını (alt klasörler dahil) veya tek tek LoRA dosyalarını kapat / geri aç
- Önizleme: neyin kapatılacağını önce tabloda gör, işlem günlüğü altta
- Tarih ölçütü: en yeni (oluşturma/değişiklik) · oluşturma · değiştirme
- Hazır kısayollar: son 7 / 30 / 90 / 180 / 365 gün
- **Hepsini Aç:** `.disabled` olan tüm LoRA'ları geri açar
- Son kullanılan klasörler açılır listede, iptal düğmesi, uzun taramalar arayüzü dondurmaz
- Koyu tema (varsayılan) / açık tema, TR / EN arayüz, ayarlar kapanıp açılınca hatırlanır

### Kurulum ve çalıştırma

Python 3.10+ gerekir.

```bash
git clone https://github.com/BuRsTFiRe47/lora-cutoff.git
cd lora-cutoff
pip install -r requirements.txt
python main.py
```

Windows'ta `run.bat`, Linux/macOS'ta `run.sh` yeterli (sanal ortamı kendi kurar).

### Kullanım

**Tarihe göre**

1. **Gözat** ile `...\models\Lora` klasörünü seç.
2. Kesim tarihini seç (ör. *Son 30 gün*). Bu tarihten **önceki** LoRA'lar kapatılır; bu tarih ve sonrası görünür kalır.
3. Gerekirse istisnaları ekle.
4. **Eskileri Devre Dışı Bırak**'a bas.
5. reForge'da *Extra Networks → LoRA → Refresh*. Artık sadece güncelleri görürsün.
6. Hepsini görmek istediğinde **Hepsini Aç**'a bas, reForge'da tekrar Refresh yap.

**Elle seç**

*Elle seç* sekmesinde **Kapat** veya **Aç** modunu seç, sonra **Klasör seç…** ile bir klasörün tamamını (alt klasörler dahil) ya da **LoRA dosyalarını seç…** ile birden fazla dosyayı işle. Aç modunda dosya seçici sadece `.disabled` dosyaları listeler. Bu sekmede tarih ve istisna listesi uygulanmaz, seçtiğin her şey işlenir.

<p align="center">
  <img src="docs/screenshot-manual.png" alt="Elle seç sekmesi" width="560">
</p>

### Nasıl çalışır?

Devre dışı bırakma, dosya adının sonuna `.disabled` eklemektir (`foo.safetensors` → `foo.safetensors.disabled`). reForge yalnızca `.safetensors`, `.pt`, `.ckpt` uzantılı dosyaları listelediği için yeniden adlandırılan dosyalar listeden kaybolur. Dosya tarihleri korunur; yanındaki önizleme görselleri ve `.json` dosyalarına dokunulmaz.

### Notlar

- Tarih ölçütü "En yeni" iken dosya, oluşturma **veya** değiştirme tarihinden biri yeniyse görünür kalır (indirme tarihi korunmasa da yeni indirdiklerin kaybolmaz). Linux'ta oluşturma tarihi bulunmadığı için "Değiştirme" önerilir.
- **Hepsini Aç**, klasördeki **tüm** `.disabled` LoRA'ları geri açar; elle `.disabled` yaptıkların dahil.
- Hiçbir dosyanın üzerine yazılmaz. Aynı adlı kopya varsa (ör. kapattığın LoRA'yı sonradan yeniden indirdiysen) ikisi de korunur, yeni gelen dosyanın adına `(2)` eklenir (`foo (2).safetensors.disabled`) ve günlükte listelenir. Gereksiz kopyayı sonra elle silebilirsin.
- Ayarlar taşınabilir: exe'nin yanındaki `config.json` dosyasında tutulur (kaynaktan çalıştırınca `main.py`'nin yanında). Beklenmeyen hatalar aynı yerdeki `error.log` dosyasına yazılır. Klasör yazılamıyorsa (ör. `Program Files`) eski konum kullanılır: Windows'ta `%APPDATA%\LoraCutoff`, Linux'ta `~/.config/LoraCutoff`.
- Eski sürümlerden gelen ayarlar ilk açılışta otomatik olarak exe'nin yanına kopyalanır, kopya doğrulandıktan sonra eski dosya silinir.
- Dosya işlenemezse (başka bir program kullanıyor olabilir, örn. reForge o LoRA'yı o an yüklediyse) hata satırı günlükte ve uyarı penceresinde gösterilir.

### Geliştirme

```bash
python -m unittest discover -s tests -t . -v
```

### Lisans

[MIT](LICENSE)

---

## English

Is your LoRA folder bloated? **LoRA Cutoff** disables every LoRA *older* than a date you pick with one click, so reForge / A1111 / Forge only list the recent ones. When you're done, **Enable All** brings everything back. Nothing is deleted, moved, or modified.

### Features

- **Two tabs:** *By date* (disable everything older than a cutoff) and *Pick manually* (date-independent: disable or enable any folder or LoRAs you choose)
- One click: **Disable Old LoRAs** (confirmation prompt optional)
- Subfolders included (can be turned off)
- **Exception list:** file/folder names, relative paths or `*` / `?` patterns (e.g. `Favorites`, `*pony*`, `Characters/New`). Matches are never disabled; if a folder matches, everything inside is kept
- **Pick manually:** disable / re-enable a whole folder (subfolders included) or individual LoRA files
- Preview what will be disabled before doing it, with an activity log below
- Date basis: newest (created/modified) · created · modified
- Quick presets: last 7 / 30 / 90 / 180 / 365 days
- **Enable All:** restores every `.disabled` LoRA
- Recent folders in a dropdown, cancel button, long scans never freeze the UI
- Dark theme (default) / light theme, TR / EN interface, settings remembered between runs

### Install & run

Requires Python 3.10+.

```bash
git clone https://github.com/BuRsTFiRe47/lora-cutoff.git
cd lora-cutoff
pip install -r requirements.txt
python main.py
```

On Windows just run `run.bat`, on Linux/macOS `run.sh` (they set up their own virtual environment).

### Usage

**By date**

1. Click **Browse** and pick your `...\models\Lora` folder.
2. Pick the cutoff date (e.g. *Last 30 days*). LoRAs **older** than it are disabled; that date and newer stay visible.
3. Add exceptions if needed.
4. Click **Disable Old LoRAs**.
5. In reForge press *Extra Networks → LoRA → Refresh*. Only the recent ones are listed now.
6. To see everything again, click **Enable All** and Refresh in reForge.

**Pick manually**

In the *Pick manually* tab choose **Disable** or **Enable**, then use **Pick folder…** to process a whole folder (subfolders included) or **Pick LoRA files…** to multi-select files. In Enable mode the file picker only lists `.disabled` files. Date and exceptions are not applied in this tab; everything you pick is processed.

<p align="center">
  <img src="docs/screenshot-light.png" alt="Light theme" width="560">
</p>

### How it works

Disabling means appending `.disabled` to the file name (`foo.safetensors` → `foo.safetensors.disabled`). reForge only lists files ending in `.safetensors`, `.pt` or `.ckpt`, so renamed files vanish from the list. File dates are preserved; preview images and `.json` files next to the LoRA are left untouched.

### Notes

- With the "Newest" basis, a file stays visible if either its created **or** modified date is recent (so fresh downloads never disappear even if the download date wasn't preserved). Linux has no creation time, so "Modified" is recommended there.
- **Enable All** re-enables **every** `.disabled` LoRA in the folder, including ones you renamed yourself.
- Nothing is ever overwritten. If a same-named copy exists (e.g. you re-downloaded a LoRA you had disabled), both are kept: `(2)` is added to the incoming file's name (`foo (2).safetensors.disabled`) and it is listed in the log. You can delete the redundant copy by hand afterwards.
- Settings are portable: they live in `config.json` next to the exe (next to `main.py` when run from source). Unexpected errors go to `error.log` in the same place. If that folder isn't writable (e.g. `Program Files`) the old location is used: `%APPDATA%\LoraCutoff` on Windows, `~/.config/LoraCutoff` on Linux.
- Settings from earlier versions are copied next to the exe on first start; once the copy is verified, the old file is deleted.
- If a file can't be processed (another program may be using it, e.g. reForge has that LoRA loaded right now), the error line is shown in the log and in a warning dialog.

### Development

```bash
python -m unittest discover -s tests -t . -v
```

### License

[MIT](LICENSE)
