# frozen_string_literal: true

require "json"
require "open3"
require "stringio"
require "timeout"

class CheckpointMismatch < StandardError; end

def current_attempt_number
  ReportportalCucumber.current_runtime.runtime_context.current_scenario_item.metadata.fetch(:attempt)
end

def record_giveup_checkpoint(observed)
  expected = observed.fetch("expected").to_s
  actual = observed.fetch("actual").to_s
  unit = observed.fetch("unit").to_s
  raise "Invalid checkpoint fields" if [expected, actual, unit].any?(&:empty?)

  item = ReportportalCucumber.current_runtime.runtime_context.current_scenario_item
  audit = observed.except("fragments").merge("attempt" => current_attempt_number, "uuid" => item.uuid)
  File.write(File.join(ENV.fetch("CAPTURE_DIR"), "attempt-#{current_attempt_number}.json"), audit.to_json)
  return if expected == actual

  raise CheckpointMismatch, "Expected #{expected} #{unit}, observed #{actual} #{unit}",
        [File.join("features", "step_definitions", File.basename(__FILE__)) + ":#{__LINE__ - 1}"]
end

def emit_diagnostic_pages(count)
  count.times do |i|
    rp_log("diagnostic sample #{i + 1} · monotonic #{Process.clock_gettime(Process::CLOCK_MONOTONIC, :nanosecond)} ns", :debug)
  end
end

def attach_synthetic_note
  rp_attach(StringIO.new("synthetic attachment only"), mime: "text/plain",
            name: "note.txt", message: "Run note")
end

def extract_fragment_texts(record)
  record.fetch("fragments").map do |entry|
    entry.is_a?(Hash) ? entry.fetch("text").to_s : entry.to_s
  end
end

def advance_driver_step
  record =
    if @driver_steps
      step = @driver_steps.fetch(@step_index)
      @step_index += 1
      step
    else
      @commands.puts("next")
      JSON.parse(Timeout.timeout(60) { @events.readline })
    end
  messages = extract_fragment_texts(record)
  messages.each { |text| rp_log(text) }
  @sent << messages
  record
end

Given("a clearing book prepared for give-up") do
  @sent = []
  @step_index = 0
  @driver_steps = nil
  @driver_meta = {}
  capture = ENV.fetch("CAPTURE_DIR")

  if ENV["M32R_DRIVER_JSON"] && !ENV["M32R_DRIVER_JSON"].empty?
    payload = JSON.parse(File.read(ENV.fetch("M32R_DRIVER_JSON")))
    @driver_steps = payload.fetch("steps")
    raise "Expected 4 steps in driver JSON" unless @driver_steps.size == 4

    @driver_meta = payload
  else
    root = ENV.fetch("MCS_ROOT")
    child_env = {
      "MCS_PORT" => ENV.fetch("MCS_PORT", "18932"),
      "MCS_ROOT" => root,
      "MCS_URL" => ENV.fetch("MCS_URL", "http://127.0.0.1:18932"),
      "MCS_HOME" => ENV.fetch("MCS_HOME"),
      "PATH" => "/usr/bin:/bin",
      "PYTHONUTF8" => "1",
      "PYTHONDONTWRITEBYTECODE" => "1"
    }
    args = [File.join(root, ".venv/bin/python"), ENV.fetch("MCS_DRIVER"), ENV.fetch("FAMILY", "J03"),
            "--receipt", File.join(capture, "mcs-#{current_attempt_number}.json")]
    args << "--control" if current_attempt_number == 2
    @commands, @events, @driver = Open3.popen2(child_env, *args, unsetenv_others: true)
  end

  advance_driver_step
  extra = @driver_meta.fetch("extra_diagnostic_pages", 0).to_i
  emit_diagnostic_pages(extra) if extra.positive?
end

When("I submit the give-up instructions") do
  advance_driver_step
end

When("I read the clearing records") do
  advance_driver_step
  attach_synthetic_note if @driver_meta.fetch("attach_note", true)
end

Then("the give-up checkpoint should match") do
  observed = advance_driver_step
  if @driver
    @commands.close
    raise "Driver script failed" unless Timeout.timeout(60) { @driver.value.success? && @events.eof? }

    @events.close
  end
  File.write(File.join(ENV.fetch("CAPTURE_DIR"), "sent-#{current_attempt_number}.json"), @sent.to_json)
  checkpoint = observed.key?("expected") ? observed : @driver_meta
  record_giveup_checkpoint(checkpoint)
end

Given("a smoke clearing fixture") do
  @sent = []
  msg = "09:00 Give-Up request G1 submitted for T17/L 6 lots"
  rp_log(msg)
  @sent << [msg]
  emit_diagnostic_pages(20)
end

When("I record the smoke entries") do
  msg = "09:05 Receipt for G1: receiver B accepted request"
  rp_log(msg)
  @sent << [msg]
end

When("I read back the smoke subtotal") do
  msg = "10:10 Query returned T17/L v2 quantity 7 lots"
  rp_log(msg)
  @sent << [msg]
  attach_synthetic_note
end

Then("the smoke checkpoint should fail as expected") do
  msg = "10:11 Assertion expected 6 lots actual 7 lots"
  rp_log(msg)
  @sent << [msg]
  File.write(File.join(ENV.fetch("CAPTURE_DIR"), "sent-#{current_attempt_number}.json"), @sent.to_json)
  record_giveup_checkpoint("expected" => "6", "actual" => "7", "unit" => "lots")
end
