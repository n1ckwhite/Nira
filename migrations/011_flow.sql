ALTER TABLE issues ADD COLUMN service_class TEXT NOT NULL DEFAULT 'Standard'
    CHECK (service_class IN ('Standard', 'Expedite', 'Fixed Date', 'Intangible'));
