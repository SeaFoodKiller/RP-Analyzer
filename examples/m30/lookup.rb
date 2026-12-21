# A service caller may look up one exact target.
require 'net/http'
require 'json'
url = ENV.fetch('ANALYZER_URL')
abort unless url.match?(%r{\Ahttp://127\.0\.0\.1:[0-9]{1,5}\z})
uri = URI(url + '/api/v1/investigations')
uri.query = URI.encode_www_form(project: 'clearing-lab', launch_id: 10562, failed_item_id: 89731)
http = Net::HTTP.new(uri.host, uri.port, nil)
response = http.get(uri.request_uri, 'Authorization' => 'Bearer ' + ENV.fetch('ANALYZER_CI_CALLER'))
abort unless response.code == '200'
puts JSON.generate(JSON.parse(response.body))
