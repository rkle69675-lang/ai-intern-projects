-- Create courts table (if not already created)
CREATE TABLE IF NOT EXISTS courts (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    court_name VARCHAR(100) NOT NULL,
    sport_type VARCHAR(50) NOT NULL,
    location VARCHAR(255),
    capacity INT NOT NULL DEFAULT 1,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_modified_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    created_by VARCHAR(255) DEFAULT 'SYSTEM',
    last_modified_by VARCHAR(255) DEFAULT 'SYSTEM'
);

-- Create bookings table (if not already created).
-- uk_booking_slot is the last line of defence against duplicate bookings:
-- at most one row may exist per court + date + time slot. A cancelled
-- booking keeps its row, so re-booking a freed slot reactivates that row
-- (see BookingService.create) instead of inserting a second one.
CREATE TABLE IF NOT EXISTS bookings (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    court_id BIGINT NOT NULL,
    customer_id BIGINT NOT NULL,
    booking_date DATE NOT NULL,
    start_time TIME NOT NULL,
    end_time TIME NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'BOOKED',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_modified_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    created_by VARCHAR(255) DEFAULT 'SYSTEM',
    last_modified_by VARCHAR(255) DEFAULT 'SYSTEM',
    CONSTRAINT fk_bookings_court FOREIGN KEY (court_id)
        REFERENCES courts(id)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,
    CONSTRAINT fk_bookings_customer FOREIGN KEY (customer_id)
        REFERENCES customers(id)
        ON DELETE CASCADE
        ON UPDATE CASCADE,
    CONSTRAINT uk_booking_slot UNIQUE (court_id, booking_date, start_time, end_time)
);

-- Seed courts (campus sports venues)
INSERT INTO courts (court_name, sport_type, location, capacity) VALUES
    ('羽毛球馆 1 号场', 'BADMINTON', '体育馆 2 楼', 1),
    ('篮球场 1 号场', 'BASKETBALL', '室外篮球场东区', 2),
    ('乒乓球台 1 号', 'TABLE_TENNIS', '体育馆 1 楼', 1);
