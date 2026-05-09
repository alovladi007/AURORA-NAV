-- Row-Level Security for Multi-Tenancy

-- Enable RLS on tables
ALTER TABLE missions ENABLE ROW LEVEL SECURITY;
ALTER TABLE simulations ENABLE ROW LEVEL SECURITY;
ALTER TABLE navigation_solutions ENABLE ROW LEVEL SECURITY;

-- Policies: Users can only see their organization's data
CREATE POLICY tenant_isolation_missions ON missions
    USING (organization_id = current_setting('app.current_organization_id')::int);

CREATE POLICY tenant_isolation_simulations ON simulations
    USING (organization_id = current_setting('app.current_organization_id')::int);

CREATE POLICY tenant_isolation_nav ON navigation_solutions
    USING (organization_id = current_setting('app.current_organization_id')::int);

-- Function to set tenant context
CREATE OR REPLACE FUNCTION set_tenant_context(org_id int)
RETURNS void AS $$
BEGIN
    PERFORM set_config('app.current_organization_id', org_id::text, false);
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;
