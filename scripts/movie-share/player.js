'use strict';
const token = location.hash.slice(1), title = document.querySelector('#title'), message = document.querySelector('#message'), video = document.querySelector('#video');
async function openMovie() {
  try {
    const response = await fetch('/api/open', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({token}),cache:'no-store'});
    if (!response.ok) throw new Error('This link is unavailable, expired, or revoked. Ask the sender for a new link.');
    const data = await response.json(); title.textContent = data.title;
    document.querySelector('#expiry').textContent = 'Available until ' + new Date(data.expires*1000).toLocaleString();
    if (data.status === 'error') throw new Error('The sharing copy could not be prepared. Please contact the sender.');
    if (data.status !== 'ready') {message.textContent = 'Your movie is being prepared. '+Math.round(data.progress)+'% complete.'; setTimeout(openMovie,5000);return;}
    message.textContent = 'Press play when you’re ready.'; video.hidden=false;video.src=data.stream;
    video.addEventListener('error',()=>{message.textContent='Playback stopped. The link may have expired or been revoked. Refresh to check.';});
  } catch (error) {message.textContent=error.message;}
}
if (/^[A-Za-z0-9_-]{43}$/.test(token)) openMovie(); else message.textContent='Open the complete movie link your sender gave you.';
