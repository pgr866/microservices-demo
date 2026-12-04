package main

import "gopkg.in/yaml.v2"

func init() {
	var out map[string]string
	_ = yaml.Unmarshal([]byte("a: b"), &out)
}
