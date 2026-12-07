import { Link } from 'react-router-dom';
import { hairline } from '../styles/hairline';
import type { AuthMode } from './AuthModal';

type HeaderProps = {
  isLoggedIn: boolean;
  onAuthOpen: (mode: AuthMode) => void;
  onLogout: () => void;
};

export function Header(_props: HeaderProps) {
  return (
    <header className={hairline.header}>
      <div className="max-w-[1440px] mx-auto flex items-center justify-between h-20 px-8">
        <Link
          to="/"
          className={`flex-shrink-0 cursor-pointer rounded-xl ${hairline.focusWide}`}
          aria-label="얼마지 메인으로 가기"
        >
          <img
            src="/hamalogo.png"
            alt=""
            className="h-11 w-auto object-contain"
          />
        </Link>
        <div
          className="inline-flex items-center gap-2 rounded-full border border-neutral-200 bg-neutral-50 px-4 py-2 text-xs font-semibold text-neutral-600"
          title="45,249건 실운영 수집 스냅샷 기반 검색·시세 체험 전용 데모입니다."
        >
          <span className="h-2 w-2 rounded-full bg-emerald-500" />
          검색·시세 체험 데모 · 45,249건 스냅샷
        </div>
      </div>
    </header>
  );
}
