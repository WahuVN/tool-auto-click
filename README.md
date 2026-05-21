# Auto Combo Wuthering Waves (Tieng Viet)

## Tep chinh
- `D:\TOOL\TOOL Auto Click\auto_combo.py`: chuong trinh GUI
- `D:\TOOL\TOOL Auto Click\requirements.txt`: thu vien can cai
- `D:\TOOL\TOOL Auto Click\run_auto_combo.bat`: chay nhanh
- `D:\TOOL\TOOL Auto Click\combo_config.json`: cau hinh + cac bo combo

## Cach chay
1. Mo `D:\TOOL\TOOL Auto Click\run_auto_combo.bat`
2. Nen chay bang quyen Administrator de phim nong on dinh

## Chuc nang moi
- Giao dien full tieng Viet
- Co tuy chon `Chi chay khi dung cua so game` (co the bo check de test nhanh)
- Co bo ghi combo thuc te:
  - `Bat dau ghi` -> vao game danh combo that
  - `Dung ghi va nap` -> tool tu tinh delay va nap vao danh sach buoc
  - `Huy ghi` -> bo ban ghi dang thu
  - Hoac bam phim `Mui ten sang phai` de toggle bat/dung ghi nhanh
- Quan ly nhieu bo combo:
  - Chon bo combo
  - Tai bo
  - Luu bo hien tai
  - Tao bo moi
  - Xoa bo
- Chinh delay truc tiep:
  - Nut `-`/`+` cho `Hold` va `Gap` o tung buoc
  - Nut `Cham hon +10%` va `Nhanh hon -10%` cho toan bo combo
  - Phim nong tang/giam delay toan bo

## Phim nong mac dinh
- `F6`: Bat/Tat Combo
- `F7`: Bat/Tat Click
- `F8`: Dung khan cap
- `F10`: Thoat
- `F11`: Tang delay toan bo
- `F9`: Giam delay toan bo
- `Right`: Bat/Dung ghi combo

## Luu y
- Tool chi bam phim/click khi cua so foreground dang o dung thu muc game da cai dat.
- Dung macro trong game online co the vi pham dieu khoan su dung.

## Meo ghi combo chuan
1. Tat combo dang chay truoc khi ghi
2. Bam `Bat dau ghi`
3. Alt+Tab sang game, danh combo that 1 vong
4. Quay lai app, bam `Dung ghi va nap`
5. Xem danh sach step, sua hold/gap neu can

## Neu bam trong game khong chay
1. Chay game va tool cung quyen Administrator
2. Nhin dong `Cua so dang dung` trong app de kiem tra dang focus dung game
3. Tam bo check `Chi chay khi dung cua so game`, bam `Ap dung`, roi thu lai
4. Neu da tat check ma van khong chay thi game co the chan input gia lap

## Setup API tao anh 9Router
1. Copy `D:\TOOL\TOOL Auto Click\.env.9router.example` thanh `D:\TOOL\TOOL Auto Click\.env.9router`
2. Dien bien:
   - `NINEROUTER_URL=https://...`
   - `NINEROUTER_KEY=...` (neu server bat auth)
3. Kiem tra model:
   - `python nine_router_image.py discover`
4. Tao anh va luu file:
   - `python nine_router_image.py generate --model openai/dall-e-3 --prompt "watercolor mountains at sunrise" --size 1024x1024 --output out.png`

### Lenh mau khac
- Lay URL thay vi file binary:
  - `python nine_router_image.py generate --model gemini/gemini-3-pro-image-preview --prompt "neon city" --response-format url`
- Lay base64 va tu dong ghi ra file:
  - `python nine_router_image.py generate --model openai/dall-e-3 --prompt "retro game pixel art" --response-format b64_json --output out.png`

### Chay bang batch
- `D:\TOOL\TOOL Auto Click\run_9router_image.bat`
