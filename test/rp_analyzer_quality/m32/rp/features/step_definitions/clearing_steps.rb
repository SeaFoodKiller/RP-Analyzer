# frozen_string_literal: true

require "open3"

class CheckpointMismatch < StandardError; end

def attempt
  ReportportalCucumber.current_runtime.runtime_context.current_scenario_item.metadata.fetch(:attempt)
end

def record_checkpoint(observed)
  expected, actual, unit = observed.fetch_values("expected", "actual", "unit")
  raise "Invalid checkpoint" unless [expected, actual, unit].all? { |s| s.is_a?(String) && !s.empty? }

  item = ReportportalCucumber.current_runtime.runtime_context.current_scenario_item
  audit = observed.except("fragments").merge("attempt" => attempt, "uuid" => item.uuid)
  File.write(File.join(ENV.fetch("CAPTURE_DIR"), "attempt-#{attempt}.json"), audit.to_json)
  return if expected == actual

  raise CheckpointMismatch, "Expected #{expected} #{unit}, observed #{actual} #{unit}",
        [File.join("features", "step_definitions", File.basename(__FILE__)) + ":#{__LINE__ - 1}"]
end

def record_pages
  20.times do |i|
    rp_log("diagnostic sample #{i + 1} · monotonic #{Process.clock_gettime(Process::CLOCK_MONOTONIC, :nanosecond)} ns", :debug)
  end
end

def attach_note
  rp_attach(StringIO.new("synthetic attachment only"), mime: "text/plain",
            name: "note.txt", message: "Run note")
end

def read_step
  @commands.puts("next")
  record = JSON.parse(Timeout.timeout(60) { @events.readline })
  messages = record.fetch("fragments").map { |fragment| fragment.fetch("text") }
  messages.each { |text| rp_log(text) }
  @sent << messages
  record
end

Given("a fresh clearing book") do
  @sent = []
  capture = ENV.fetch("CAPTURE_DIR")
  root = ENV.fetch("MCS_ROOT")
  child_env = { "MCS_PORT" => "18932", "MCS_ROOT" => root, "MCS_URL" => "http://127.0.0.1:18932", "MCS_HOME" => ENV.fetch("MCS_HOME"), "PATH" => "/usr/bin:/bin",
                "PYTHONUTF8" => "1", "PYTHONDONTWRITEBYTECODE" => "1" }
  args = [File.join(root, ".venv/bin/python"), ENV.fetch("MCS_DRIVER"), ENV.fetch("FAMILY"),
          "--receipt", File.join(capture, "mcs-#{attempt}.json")]
  args << "--control" if attempt == 2
  @commands, @events, @driver = Open3.popen2(child_env, *args, unsetenv_others: true)
  read_step
  record_pages if ENV.fetch("FAMILY") == "J02"
end

When("I submit the instructions") { read_step }

When("I read the clearing records") do
  read_step
  attach_note
end

Then("the checkpoint should match") do
  observed = read_step
  @commands.close
  raise "Driver failed" unless Timeout.timeout(60) { @driver.value.success? && @events.eof? }

  @events.close
  File.write(File.join(ENV.fetch("CAPTURE_DIR"), "sent-#{attempt}.json"), @sent.to_json)
  record_checkpoint(observed)
end

Given("the numbers 2 and 3") do
  @numbers = [2, 3]
  rp_log("Received two entries")
  record_pages
end
When("I add them") { @sum = @numbers.sum; rp_log("Adding the entries") }
When("I display the sum") { rp_log("Sum is #{@sum}"); attach_note }
Then("my subtotal should match") do
  record_checkpoint("expected" => attempt == 1 ? "6" : "5", "actual" => @sum.to_s, "unit" => "points")
end
