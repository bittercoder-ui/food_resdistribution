-- Schema definition for Food Expiry Redistribution Network

-- 1. Users Table
CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL,
    role TEXT CHECK (role IN ('DONOR', 'RECIPIENT', 'LOGISTICS')),
    address TEXT,
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    contact_email TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- 2. Food Inventory Listings Table
CREATE TABLE IF NOT EXISTS donations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    donor_id UUID REFERENCES users(id),
    food_name TEXT NOT NULL,
    food_category TEXT NOT NULL, -- Prepared, Produce, Bakery, Dairy
    quantity_kg DOUBLE PRECISION NOT NULL,
    expiry_time TIMESTAMP WITH TIME ZONE NOT NULL,
    storage_type TEXT DEFAULT 'Room Temp', -- Room Temp, Refrigerated, Frozen
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    status TEXT DEFAULT 'AVAILABLE', -- AVAILABLE, MATCHED, IN_TRANSIT, DELIVERED, EXPIRED
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- 3. Claims & Redistribution Transactions Table
CREATE TABLE IF NOT EXISTS claims (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    donation_id UUID REFERENCES donations(id),
    recipient_id UUID REFERENCES users(id),
    allocated_quantity_kg DOUBLE PRECISION NOT NULL,
    status TEXT DEFAULT 'PENDING', -- PENDING, IN_TRANSIT, COMPLETED
    claimed_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- 4. Logistics Routes Log Table
CREATE TABLE IF NOT EXISTS routes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    driver_id UUID REFERENCES users(id),
    waypoint_order JSONB NOT NULL,
    estimated_distance_km DOUBLE PRECISION,
    route_payload JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);
