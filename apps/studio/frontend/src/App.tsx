import AppRouter from "./app/AppRouter";
import { AuthProvider, StudioProvider } from "./state";

export default function App() {
  return (
    <AuthProvider>
      <StudioProvider>
        <AppRouter />
      </StudioProvider>
    </AuthProvider>
  );
}
