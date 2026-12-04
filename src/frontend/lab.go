package main

var visits int

func visit(done chan<- struct{}) {
	visits++
	done <- struct{}{}
}
