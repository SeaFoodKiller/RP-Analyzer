# frozen_string_literal: true

require "reportportal_cucumber"

World(ReportportalCucumber::Cucumber::World)

# Subscribe after the SDK. The scenario is now open and its first step hasn't started.
class ScenarioJournal
  include ReportportalCucumber::Cucumber::World

  def initialize(config)
    sdk = ReportportalCucumber.current_runtime
    return if ENV["RP_ENABLED"] == "false"
    config.on_event(:test_case_started) do |_event|
      scenario = sdk.runtime_context.current_scenario_item
      rp_log("Test plan — #{scenario.name}")
    end
    config.on_event(:test_run_finished) do |_event|
      File.write(File.join(ENV.fetch("CAPTURE_DIR"), "delivery.json"), sdk.reporting_receipt.to_h.to_json)
    end
  end
end
