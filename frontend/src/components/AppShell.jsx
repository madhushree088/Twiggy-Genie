import { useCallback, useEffect, useState } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import { Bot, House, Menu, ShoppingBag, UserRound, X, ClipboardList, Settings, Users } from 'lucide-react';
import { Brand } from './Brand';
import { api, explainError } from '../lib/api';
import { cartItemCount } from '../lib/cartCount';
import { useSession } from '../lib/session';

const navItems = [
  { to: '/home', label: 'Discover', icon: House },
  { to: '/genie', label: 'Ask Genie', icon: Bot },
  { to: '/orders', label: 'My Orders', icon: ClipboardList },
  { to: '/groups', label: 'Group orders', icon: Users },
  { to: '/profile', label: 'Profile', icon: UserRound },
  { to: '/settings', label: 'Settings', icon: Settings },
];

export function AppShell() {
  const { token, profile } = useSession();
  const [menuOpen, setMenuOpen] = useState(false);
  const [cart, setCart] = useState(null);
  const [cartError, setCartError] = useState('');
  const location = useLocation();

  const updateCart = useCallback((data) => {
    setCart(data);
    setCartError('');
  }, []);
  const refreshCart = useCallback(async () => {
    try {
      const data = await api.cart(token);
      updateCart(data);
      return data;
    } catch (error) {
      setCartError(explainError(error));
      return null;
    }
  }, [token, updateCart]);

  useEffect(() => {
    let active = true;
    api.cart(token).then((data) => { if (active) updateCart(data); })
      .catch((error) => active && setCartError(explainError(error)));
    return () => { active = false; };
  }, [token, location.pathname, updateCart]);

  useEffect(() => { setMenuOpen(false); }, [location.pathname]);

  const count = cartItemCount(cart);
  const activeNav = (to) => location.pathname === to || (to === '/home' && location.pathname.startsWith('/restaurant/'));

  return <div className="app-shell">
    <aside className="sidebar">
      <NavLink className="brand-link sidebar-brand-link" to="/home" aria-label="Twiggy Genie home"><Brand /></NavLink>
      <span className="sidebar-section-label">Your space</span>
      <nav className="sidebar-nav" aria-label="Main navigation">
        <div className="sidebar-nav-links">
          {navItems.map(({ to, label, icon: Icon }) => <NavLink key={to} to={to} className={({ isActive }) => `nav-link ${isActive || activeNav(to) ? 'is-active' : ''}`}>
            <Icon size={17} /><span>{label}</span>
          </NavLink>)}
        </div>
        <NavLink to="/cart" className={({ isActive }) => `cart-nav sidebar-cart ${isActive ? 'is-active' : ''}`} aria-label={`Cart, ${count} items`}>
          <ShoppingBag size={17} /><span>Cart</span><b className="cart-count">{count}</b>
        </NavLink>
      </nav>
      <div className="sidebar-note">
        <span className="sidebar-note-icon"><ShoppingBag size={16} /></span>
        <span>Good food, made personal.</span>
      </div>
    </aside>
    <div className="app-main-column">
      <header className="topbar">
        <div className="topbar-inner">
          <NavLink className="brand-link mobile-brand-link" to="/home" aria-label="Twiggy Genie home"><Brand /></NavLink>
          <div className="topbar-actions">
            <NavLink to="/cart" className={({ isActive }) => `cart-nav mobile-cart ${isActive ? 'is-active' : ''}`} aria-label={`Cart, ${count} items`}>
              <ShoppingBag size={18} /><span>Cart</span><b className="cart-count">{count}</b>
            </NavLink>
            <button className="mobile-menu-button" onClick={() => setMenuOpen((open) => !open)} aria-label={menuOpen ? 'Close menu' : 'Open menu'}>
              {menuOpen ? <X size={22} /> : <Menu size={22} />}
            </button>
          </div>
        </div>
        {menuOpen && <nav className="mobile-menu" aria-label="Mobile navigation">
          {navItems.map(({ to, label, icon: Icon }) => <NavLink key={to} to={to} className={({ isActive }) => `mobile-link ${isActive ? 'is-active' : ''}`}><Icon size={18} />{label}</NavLink>)}
          <NavLink to="/cart" className={({ isActive }) => `mobile-link ${isActive ? 'is-active' : ''}`}><ShoppingBag size={18} />My cart <span className="mobile-cart-number">{count}</span></NavLink>
        </nav>}
      </header>
      <main className="main-content"><Outlet context={{ cart, cartError, refreshCart, updateCart }} /></main>
      <footer className="site-footer"><div><Brand compact /><span>Thoughtful food, with a little magic.</span></div><small>Session for {profile?.city || 'your city'}</small></footer>
    </div>
    <nav className="bottom-nav" aria-label="Mobile navigation">
      {[navItems[0], navItems[1], { to: '/cart', label: 'Cart', icon: ShoppingBag }, navItems[2]].map(({ to, label, icon: Icon }) =>
        <NavLink key={to} to={to} className={({ isActive }) => `bottom-link ${isActive || activeNav(to) ? 'is-active' : ''}`}>
          <span className="bottom-icon-wrap"><Icon size={19} />{to === '/cart' && count > 0 && <i>{count}</i>}</span><small>{label}</small>
        </NavLink>)}
    </nav>
    {cartError && <div className="shell-error" role="status">Cart is temporarily unavailable. {cartError}</div>}
  </div>;
}
