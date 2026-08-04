/** Jarword mobile app — main entry with stack navigation and theme provider.
 *
 * Screens: Home, GraphView, DocumentView, Settings.
 * This is a stub: navigation is wired up but data is mocked.
 */

import React from 'react'
import { NavigationContainer, DarkTheme, DefaultTheme } from '@react-navigation/native'
import { createNativeStackNavigator } from '@react-navigation/native-stack'
import { StatusBar } from 'react-native'

import { ThemeProvider, useTheme } from './components/ThemeContext'
import { HomeScreen } from './screens/HomeScreen'
import { GraphViewScreen } from './screens/GraphViewScreen'
import { DocumentViewScreen } from './screens/DocumentViewScreen'
import { SettingsScreen } from './screens/SettingsScreen'

export type RootStackParamList = {
  Home: undefined
  GraphView: { projectId?: string } | undefined
  DocumentView: { documentId?: string; projectId?: string } | undefined
  Settings: undefined
}

const Stack = createNativeStackNavigator<RootStackParamList>()

function Navigation() {
  const { colors, resolved } = useTheme()

  const navTheme = resolved === 'dark'
    ? { ...DarkTheme, colors: { ...DarkTheme.colors, background: colors.background, card: colors.surface, text: colors.text, primary: colors.primary, border: colors.surfaceBorder, notification: colors.danger } }
    : { ...DefaultTheme, colors: { ...DefaultTheme.colors, background: colors.background, card: colors.surface, text: colors.text, primary: colors.primary, border: colors.surfaceBorder, notification: colors.danger } }

  return (
    <NavigationContainer theme={navTheme}>
      <StatusBar barStyle={resolved === 'dark' ? 'light-content' : 'dark-content'} />
      <Stack.Navigator
        initialRouteName="Home"
        screenOptions={{
          headerStyle: { backgroundColor: colors.surface },
          headerTintColor: colors.text,
          headerShadowVisible: false,
          contentStyle: { backgroundColor: colors.background },
        }}
      >
        <Stack.Screen
          name="Home"
          component={HomeScreen}
          options={{ title: 'Jarword' }}
        />
        <Stack.Screen
          name="GraphView"
          component={GraphViewScreen}
          options={{ title: 'Graph' }}
        />
        <Stack.Screen
          name="DocumentView"
          component={DocumentViewScreen}
          options={{ title: 'Document' }}
        />
        <Stack.Screen
          name="Settings"
          component={SettingsScreen}
          options={{ title: 'Settings' }}
        />
      </Stack.Navigator>
    </NavigationContainer>
  )
}

export default function App() {
  return (
    <ThemeProvider>
      <Navigation />
    </ThemeProvider>
  )
}
