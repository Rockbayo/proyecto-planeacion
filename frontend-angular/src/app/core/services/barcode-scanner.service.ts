import { Injectable } from '@angular/core';
import { Capacitor } from '@capacitor/core';
import { BarcodeFormat, BarcodeScanner } from '@capacitor-mlkit/barcode-scanning';

@Injectable({ providedIn: 'root' })
export class BarcodeScannerService {
  isNative(): boolean {
    return Capacitor.isNativePlatform();
  }

  async scanNative(mode: 'qr' | 'barcode' = 'barcode'): Promise<string | null> {
    if (!this.isNative()) return null;
    const { supported } = await BarcodeScanner.isSupported();
    if (!supported) return null;

    const perm = await BarcodeScanner.requestPermissions();
    if (perm.camera !== 'granted' && perm.camera !== 'limited') {
      throw new Error('Permiso de cámara denegado');
    }

    if (Capacitor.getPlatform() === 'android') {
      try {
        const { available } = await BarcodeScanner.isGoogleBarcodeScannerModuleAvailable();
        if (!available) {
          await BarcodeScanner.installGoogleBarcodeScannerModule();
        }
      } catch {
        // Si falla la comprobación previa, intentamos scan() directo
      }
    }

    const formats = mode === 'qr'
      ? [BarcodeFormat.QrCode]
      : [BarcodeFormat.QrCode, BarcodeFormat.Code128, BarcodeFormat.Ean13];

    const { barcodes } = await BarcodeScanner.scan({ formats });
    const raw = barcodes?.[0]?.rawValue || barcodes?.[0]?.displayValue || '';
    return raw.trim() || null;
  }
}
