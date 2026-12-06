# Mineral — نسخه پیش‌نمایش باسکول

این مخزن در حال حاضر شامل فایل‌های لازم برای پیش‌نمایش صفحه باسکول و توزین و برگه چاپ سه‌نسخه‌ای است.

## فایل‌ها

- `main.py` — برنامه اصلی.
- `preview_print_layout.html` — قالب چاپ سه‌نسخه‌ای بارنامه.

## دریافت فایل ZIP

یک Workflow واحد در مسیر زیر وجود دارد:

`.github/workflows/build-preview-zip.yml`

این Workflow فقط دو فایل بالا را در یک فایل ZIP کم‌حجم قرار می‌دهد:

`Mineral-Weighbridge-Preview.zip`

### اجرای ساخت ZIP

1. وارد زبانه **Actions** مخزن شوید.
2. Workflow با نام **Build Weighbridge Preview ZIP** را انتخاب کنید.
3. روی **Run workflow** بزنید.
4. پس از پایان اجرای موفق، وارد همان اجرای Workflow شوید.
5. از بخش **Artifacts**، فایل **Mineral-Weighbridge-Preview** را دریافت کنید.

با هر بار تغییر در `main.py` یا `preview_print_layout.html` در شاخه `main` نیز Workflow به‌صورت خودکار اجرا می‌شود.

## نکته

این ZIP برای مشاهده و بررسی فایل‌های برنامه تهیه می‌شود؛ به‌تنهایی تضمین‌کننده اجرای برنامه روی ویندوز نیست و شامل نصب‌کننده یا وابستگی‌های پایتون نمی‌شود.
