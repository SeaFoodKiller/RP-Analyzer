# frozen_string_literal: true

require_relative "readback"
out = File.realpath(ARGV.fetch(0))
marker = JSON.parse(File.read(File.join(out, "run.json"))).fetch("marker")
reader = ProjectAudit.new(File.dirname(out))
payload = reader.collect(marker)
raise unless JSON.parse(File.read(File.join(out, "delivery.json"))).is_a? Hash
messages = payload.filter_map { |path, v| v["content"] if path.include?("/log?") }.flatten.map { |r| r["message"] }
sent = JSON.parse(File.read(File.join(out, "sent-1.json"))).flatten
raise unless sent.all? { |s| messages.count(s) == sent.count(s) }
File.open(File.join(out, "readback.json"), "wx") { |f| f.write(payload.to_json) }
puts "#{sent.size} business messages checked"
