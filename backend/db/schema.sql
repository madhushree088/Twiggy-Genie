-- PostgreSQL schema design for M1-M6. No seed data is included.
CREATE TABLE users (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  email text NOT NULL UNIQUE,
  full_name text NOT NULL DEFAULT '',
  password_hash text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE profiles (
  user_id uuid PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  diet text NOT NULL CHECK (diet IN ('veg','jain','eggetarian','nonveg')),
  allergens text[] NOT NULL DEFAULT '{}',
  city text NOT NULL,
  budget numeric(10,2) NOT NULL CHECK (budget >= 0),
  delivery_address jsonb NOT NULL
);

CREATE TABLE restaurants (
  id text PRIMARY KEY, name text NOT NULL, city text NOT NULL, cuisine text NOT NULL,
  description text NOT NULL, lat double precision NOT NULL, lng double precision NOT NULL,
  rating numeric(2,1) NOT NULL, open_hours text NOT NULL, is_open boolean NOT NULL,
  price_band integer NOT NULL
);

CREATE TABLE dishes (
  id text PRIMARY KEY, restaurant_id text NOT NULL REFERENCES restaurants(id),
  name text NOT NULL, veg_type text NOT NULL, jain_friendly boolean NOT NULL,
  spice_level integer NOT NULL, allergens text[] NOT NULL, price numeric(10,2) NOT NULL,
  prep_minutes integer NOT NULL, rating numeric(2,1) NOT NULL
);

CREATE TABLE carts (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), user_id uuid NOT NULL REFERENCES users(id),
  status text NOT NULL DEFAULT 'active' CHECK (status IN ('active','ordered','abandoned')),
  created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX one_active_cart_per_user ON carts(user_id) WHERE status='active';

CREATE TABLE cart_items (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), cart_id uuid NOT NULL REFERENCES carts(id) ON DELETE CASCADE,
  dish_id text NOT NULL REFERENCES dishes(id), quantity integer NOT NULL CHECK (quantity > 0),
  UNIQUE(cart_id,dish_id)
);

CREATE TABLE orders (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), user_id uuid NOT NULL REFERENCES users(id),
  cart_id uuid NOT NULL REFERENCES carts(id), status text NOT NULL CHECK
  (status IN ('PLACED','ACCEPTED','PREPARING','OUT_FOR_DELIVERY','DELIVERED','CANCELLED')),
  total numeric(12,2) NOT NULL CHECK (total >= 0), delivery_address jsonb NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE order_items (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), order_id uuid NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
  dish_id text NOT NULL REFERENCES dishes(id), quantity integer NOT NULL CHECK (quantity > 0),
  unit_price numeric(10,2) NOT NULL CHECK (unit_price >= 0)
);

CREATE TABLE order_confirmations (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), user_id uuid NOT NULL REFERENCES users(id),
  cart_id uuid NOT NULL REFERENCES carts(id), cart_snapshot jsonb NOT NULL,
  total numeric(12,2) NOT NULL CHECK (total >= 0), expires_at timestamptz NOT NULL,
  consumed_at timestamptz, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX order_confirmations_user_expiry ON order_confirmations(user_id, expires_at);
