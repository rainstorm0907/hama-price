import { useState } from 'react';
import { Image as ImageIcon } from 'lucide-react';
import { hairline } from '../styles/hairline';

type ProductVisualProps = {
  imageUrl: string | null;
  name: string;
  variant?: 'card' | 'modal' | 'thumb';
  isMuted?: boolean;
};

export function ProductVisual({
  imageUrl,
  name,
  variant = 'card',
  isMuted = false,
}: ProductVisualProps) {
  const [failedUrl, setFailedUrl] = useState<string | null>(null);
  const variantClass = {
    card: 'aspect-[4/3]',
    modal: 'h-full min-h-[420px]',
    thumb: 'h-full min-h-0',
  }[variant];

  const showImage = Boolean(imageUrl) && failedUrl !== imageUrl;

  if (showImage && imageUrl) {
    return (
      <img
        src={imageUrl}
        alt={name}
        onError={() => setFailedUrl(imageUrl)}
        className={`w-full ${variantClass} object-cover bg-[#F5F5F7] ${
          isMuted ? 'opacity-60 blur-[1px]' : ''
        }`}
      />
    );
  }

  return (
    <div
      role="img"
      aria-label={`${name} 이미지 없음`}
      className={`flex w-full ${variantClass} items-center justify-center ${hairline.image} ${
        isMuted ? 'opacity-50 blur-[1.5px]' : ''
      }`}
    >
      <ImageIcon
        className={`${variant === 'modal' ? 'h-10 w-10' : 'h-7 w-7'} text-[#AEB6C2]`}
        strokeWidth={1.4}
        aria-hidden="true"
      />
    </div>
  );
}
