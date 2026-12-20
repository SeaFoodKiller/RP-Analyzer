# frozen_string_literal: true

require_relative "audit"

# Mutate only an in-memory copy of a captured J02 to qualify the offline readback checks.
dir = File.realpath(ARGV.fetch(0))
original = File.read(File.join(dir, "readback.json"))
result = Reconciliation.new(dir, JSON.parse(original)).verify
raise "Expected the paired J02 run" unless result[:family] == "J02"

def reject_change(dir, original, reason)
  pages = JSON.parse(original)
  paired = pages.values.select { |r| r["hasStats"] && r["type"] == "STEP" }
  failed = paired.find { |r| r["status"] == "FAILED" }
  retry_item = paired.find { |r| r["status"] == "PASSED" }
  yield pages, failed, retry_item
  Reconciliation.new(dir, pages).verify
  raise "Unexpected acceptance of #{reason}"
rescue RuntimeError => error
  raise unless error.message == "Readback mismatch: #{reason}"
end

reject_change(dir, original, "retry link") { |_, _, final| final["retries"][0]["id"] = final["id"] }
reject_change(dir, original, "missing page") do |pages|
  pages.delete_if { |path, _| path.include?("&page.page=2&") }
end
reject_change(dir, original, "log ownership") do |pages, failed, final|
  path = pages.keys.find { |key| key.include?("filter.eq.item=#{failed.fetch('id')}&") }
  pages[path]["content"].first["itemId"] = final["id"]
end
reject_change(dir, original, "truncation or cross-step evidence") do |pages|
  page = pages.find { |path, _| path.include?("&page.page=2&") }.last
  page["content"].first["message"] = "truncated"
end
reject_change(dir, original, "attachment scope") do |pages|
  pages.each_value { |page| page.fetch("content", []).each { |r| r.delete("binaryContent") } }
end
puts "Offline J02 matched. Rejected five changes to retry, page, owner, text and attachment."
