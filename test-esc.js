function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, c => ({ '&': '&', '<': '<', '>': '>', '"': '"', "'": '&' }[c]));
}

console.log('Test 1:', esc('<img src=x onerror=alert(1)>'));
console.log('Test 2:', esc("patient's"));
console.log('Test 3:', esc('&<>"'));